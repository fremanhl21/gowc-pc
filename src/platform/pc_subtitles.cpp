// SuperMedo God of War Collection PC - PC feature: native 4K Unicode subtitles (.srt) for cutscenes & in-game dialogue.
#include "platform/pc_subtitles.h"

#ifdef _WIN32
#include <windows.h>
#else
#include "platform/linux_compat.h"
#endif

#include <algorithm>
#include <chrono>
#include <cctype>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <sstream>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include "gowc/arena.h"
#include "platform/pc_menu.h"
#include "platform/pc_ui.h"
#include "platform/settings.h"

namespace gowc::platform::subtitles {
namespace {

namespace fs = std::filesystem;
using Clock = std::chrono::steady_clock;

struct Cue {
    float start = 0.0f;
    float end = 0.0f;
    std::string text;
    bool top = false;
};

struct Track {
    uint32_t handle = 0;
    std::string stem;
    bool is_stream = false;
    bool is_movie = false;
    Clock::time_point started;
    double paused_sec = 0.0;
    bool was_paused = false;
    Clock::time_point pause_begin;
};

std::mutex g_lock;
int g_game = 0;
bool g_indexed = false;
StreamTimeFn g_stream_time = nullptr;

// lang 1 = "en", lang 2 = "ptbr"
std::unordered_map<std::string, fs::path> g_paths[3];
std::unordered_set<std::string> g_known_stems;
std::unordered_map<std::string, std::string> g_bank_sounds;
std::unordered_map<std::string, std::vector<Cue>> g_cache[3];
std::vector<Track> g_tracks;

int sub_log_level() {
    static const int lvl = [] {
        const char* e = std::getenv("GOWC_SUB_LOG");
        return (e && *e) ? std::atoi(e) : 0;
    }();
    return lvl;
}

bool sub_log_on() { return sub_log_level() > 0; }

fs::path exe_directory() {
#ifdef _WIN32
    wchar_t buf[MAX_PATH];
    const DWORD n = GetModuleFileNameW(nullptr, buf, MAX_PATH);
    if (n == 0 || n >= MAX_PATH) return fs::current_path();
    return fs::path(buf).parent_path();
#else
    return gowc::linux_compat::exe_dir();
#endif
}

std::string to_lower_ascii(const std::string& s) {
    std::string out = s;
    for (char& ch : out) {
        if (ch >= 'A' && ch <= 'Z') ch = char(ch - 'A' + 'a');
    }
    return out;
}

std::string stem_from_path(const char* raw) {
    if (!raw || !*raw) return {};
    std::string s(raw);
    const size_t slash = s.find_last_of("/\\");
    if (slash != std::string::npos) s = s.substr(slash + 1);
    const size_t dot = s.find_last_of('.');
    if (dot != std::string::npos) s = s.substr(0, dot);
    return to_lower_ascii(s);
}

std::string clean_sound_name(const char* raw) {
    if (!raw || !*raw) return {};
    size_t len = 0;
    while (len < 16 && raw[len] != '\0') ++len;
    while (len > 0 && (raw[len - 1] == ' ' || raw[len - 1] == '\t')) --len;
    return to_lower_ascii(std::string(raw, len));
}

void scan_dir(const fs::path& dir, int lang) {
    std::error_code ec;
    if (!fs::exists(dir, ec) || !fs::is_directory(dir, ec)) return;
    for (const auto& entry : fs::directory_iterator(dir, ec)) {
        if (!entry.is_regular_file(ec)) continue;
        const fs::path p = entry.path();
        std::string ext = to_lower_ascii(p.extension().string());
        if (ext != ".srt") continue;
        std::string stem = to_lower_ascii(p.stem().string());
        if (stem.empty()) continue;
        if (g_paths[lang].find(stem) == g_paths[lang].end()) {
            g_paths[lang].emplace(stem, p);
        }
        g_known_stems.insert(stem);
    }
}

void ensure_indexed_locked() {
    if (g_indexed || g_game == 0) return;
    g_indexed = true;
    const fs::path base = exe_directory();
    const std::string gdir = g_game == 2 ? "gow2" : "gow1";
    const char* langs[3] = {nullptr, "en", "ptbr"};
    for (int lang = 1; lang <= 2; ++lang) {
        // Primary: mods/gow<N>/subtitles/<lang>/*.srt
        scan_dir(base / "mods" / gdir / "subtitles" / langs[lang], lang);
        // Fallback: subtitles/gow<N>/<lang>/*.srt
        scan_dir(base / "subtitles" / gdir / langs[lang], lang);
    }
    if (sub_log_on()) {
        gowc::log("[sub] indexed gow%d: en=%zu ptbr=%zu total_stems=%zu\n", g_game, g_paths[1].size(),
                  g_paths[2].size(), g_known_stems.size());
    }
}

bool parse_timestamp(const std::string& s, float& out_sec) {
    int hh = 0, mm = 0, ss = 0, ms = 0;
    if (std::sscanf(s.c_str(), "%d:%d:%d,%d", &hh, &mm, &ss, &ms) == 4 ||
        std::sscanf(s.c_str(), "%d:%d:%d.%d", &hh, &mm, &ss, &ms) == 4) {
        out_sec = float(hh * 3600 + mm * 60 + ss) + float(ms) * 0.001f;
        return true;
    }
    return false;
}

std::vector<Cue> parse_srt_file(const fs::path& p) {
    std::vector<Cue> cues;
    std::ifstream f(p, std::ios::binary);
    if (!f) return cues;
    std::ostringstream ss;
    ss << f.rdbuf();
    std::string content = ss.str();
    // Strip UTF-8 BOM if present
    if (content.size() >= 3 && static_cast<unsigned char>(content[0]) == 0xEF &&
        static_cast<unsigned char>(content[1]) == 0xBB && static_cast<unsigned char>(content[2]) == 0xBF) {
        content.erase(0, 3);
    }
    // Normalize CRLF -> LF
    std::string norm;
    norm.reserve(content.size());
    for (char ch : content) {
        if (ch != '\r') norm.push_back(ch);
    }

    std::istringstream in(norm);
    std::string line;
    while (std::getline(in, line)) {
        // Trim whitespace
        while (!line.empty() && (line.back() == ' ' || line.back() == '\t')) line.pop_back();
        if (line.empty()) continue;

        // Allow optional numeric index line before timestamp line
        std::string ts_line = line;
        if (ts_line.find("-->") == std::string::npos) {
            if (!std::getline(in, ts_line)) break;
        }
        const size_t arrow = ts_line.find("-->");
        if (arrow == std::string::npos) continue;
        float t0 = 0.0f, t1 = 0.0f;
        std::string a = ts_line.substr(0, arrow);
        std::string b = ts_line.substr(arrow + 3);
        while (!a.empty() && (a.front() == ' ' || a.front() == '\t')) a.erase(a.begin());
        while (!b.empty() && (b.front() == ' ' || b.front() == '\t')) b.erase(b.begin());
        if (!parse_timestamp(a, t0) || !parse_timestamp(b, t1)) continue;

        std::string body;
        while (std::getline(in, line)) {
            while (!line.empty() && (line.back() == ' ' || line.back() == '\t')) line.pop_back();
            if (line.empty()) break;
            if (!body.empty()) body.push_back('\n');
            body += line;
        }
        if (body.empty()) continue;

        Cue cue;
        cue.start = t0;
        cue.end = t1;
        if (body.rfind("{alto}", 0) == 0) {
            cue.top = true;
            body.erase(0, 6);
        }
        cue.text = std::move(body);
        cues.push_back(std::move(cue));
    }
    return cues;
}

const std::vector<Cue>* get_cues_locked(int lang, const std::string& stem) {
    if (lang < 1 || lang > 2) return nullptr;
    auto cit = g_cache[lang].find(stem);
    if (cit != g_cache[lang].end()) return &cit->second;
    auto pit = g_paths[lang].find(stem);
    if (pit == g_paths[lang].end()) return nullptr;
    auto [it, _] = g_cache[lang].emplace(stem, parse_srt_file(pit->second));
    return &it->second;
}

bool resolve_current(std::string& out_bottom, std::string& out_top) {
    out_bottom.clear();
    out_top.clear();
    const int lang = std::clamp(settings::get(settings::kSubtitles), 0, 2);
    if (lang == 0) return false;

    std::lock_guard lk(g_lock);
    ensure_indexed_locked();
    if (g_tracks.empty()) return false;

    const auto now = Clock::now();
    const bool paused = pc_menu::is_open();

    // Update timers and prune finished tracks
    for (auto it = g_tracks.begin(); it != g_tracks.end();) {
        Track& tr = *it;
        if (!tr.is_stream) {
            if (paused && !tr.was_paused) {
                tr.was_paused = true;
                tr.pause_begin = now;
            } else if (!paused && tr.was_paused) {
                tr.was_paused = false;
                tr.paused_sec += std::chrono::duration<double>(now - tr.pause_begin).count();
            }
        }

        float t = 0.0f;
        bool alive = true;
        if (tr.is_stream && g_stream_time) {
            alive = g_stream_time(tr.handle, &t);
            if (alive && t < 0.0f) {
                ++it;
                continue;
            }
            if (alive && t <= 0.0001f) {
                const double wall = std::chrono::duration<double>(now - tr.started).count();
                if (wall > 600.0) alive = false;   // safety cap
            }
        } else {
            double wall = std::chrono::duration<double>(now - tr.started).count() - tr.paused_sec;
            if (tr.was_paused) wall -= std::chrono::duration<double>(now - tr.pause_begin).count();
            t = float(std::max(0.0, wall));
            // Determine max end across available languages for pruning
            float max_end = 0.0f;
            for (int l = 1; l <= 2; ++l) {
                if (const auto* cs = get_cues_locked(l, tr.stem)) {
                    for (const auto& c : *cs) max_end = std::max(max_end, c.end);
                }
            }
            if (max_end <= 0.0f || t > max_end + 0.25f) alive = false;
        }

        if (!alive) {
            it = g_tracks.erase(it);
            continue;
        }

        const auto* cues = get_cues_locked(lang, tr.stem);
        if (cues) {
            for (const auto& c : *cues) {
                if (t >= c.start && t <= c.end) {
                    if (c.top) {
                        if (out_top.empty() || tr.is_movie) out_top = c.text;
                    } else {
                        if (out_bottom.empty() || tr.is_movie) out_bottom = c.text;
                    }
                }
            }
        }
        ++it;
    }

    return !out_bottom.empty() || !out_top.empty();
}

}  // namespace

void set_audio_callbacks(int game_num, StreamTimeFn stream_time, SoundPlayingFn sound_playing) {
    (void)sound_playing;
    std::lock_guard lk(g_lock);
    if (game_num > 0) g_game = game_num;
    if (stream_time) g_stream_time = stream_time;
    ensure_indexed_locked();
}

static std::string bank_key(const char* bank_name, int index) {
    if (!bank_name || !*bank_name) return {};
    size_t len = 0;
    while (len < 16 && bank_name[len] != '\0') ++len;
    while (len > 0 && (bank_name[len - 1] == ' ' || bank_name[len - 1] == '\t')) --len;
    std::string k = to_lower_ascii(std::string(bank_name, len));
    k.push_back(':');
    k += std::to_string(index);
    return k;
}

void register_bank_sound(const char* bank_name, int index, const char* sound_name) {
    if (!bank_name || !*bank_name || !sound_name || !*sound_name) return;
    const std::string key = bank_key(bank_name, index);
    const std::string nm = clean_sound_name(sound_name);
    if (key.empty() || nm.empty()) return;
    std::lock_guard lk(g_lock);
    g_bank_sounds[key] = nm;
}

void on_bank_sound_start(uint32_t handle, const char* bank_name, int index) {
    if (!handle || !bank_name || !*bank_name) return;
    const std::string key = bank_key(bank_name, index);
    if (key.empty()) return;
    std::string resolved;
    {
        std::lock_guard lk(g_lock);
        auto it = g_bank_sounds.find(key);
        if (it == g_bank_sounds.end()) return;
        resolved = it->second;
    }
    on_sound_start(handle, resolved.c_str());
}

void on_stream_start(uint32_t handle, const char* filename) {
    if (!handle || !filename || !*filename) return;
    const std::string stem = stem_from_path(filename);
    if (stem.empty()) return;
    const bool is_movie = std::strstr(filename, "_movies") != nullptr || std::strstr(filename, "_MOVIES") != nullptr;

    std::lock_guard lk(g_lock);
    ensure_indexed_locked();
    if (sub_log_on()) {
        gowc::log("[sub] stream start handle=%08x stem=%s movie=%d known=%d path=%s\n", handle, stem.c_str(),
                  int(is_movie), int(g_known_stems.count(stem) > 0), filename);
    }
    if (g_known_stems.find(stem) == g_known_stems.end()) return;

    g_tracks.erase(std::remove_if(g_tracks.begin(), g_tracks.end(),
                                  [handle](const Track& t) { return t.handle == handle; }),
                   g_tracks.end());
    Track tr;
    tr.handle = handle;
    tr.stem = stem;
    tr.is_stream = true;
    tr.is_movie = is_movie;
    tr.started = Clock::now();
    g_tracks.push_back(std::move(tr));
    if (g_tracks.size() > 8) g_tracks.erase(g_tracks.begin());
}

void on_sound_start(uint32_t handle, const char* sound_name) {
    if (!handle || !sound_name || !*sound_name) return;
    const std::string name = clean_sound_name(sound_name);
    if (name.empty()) return;

    std::lock_guard lk(g_lock);
    ensure_indexed_locked();
    if (sub_log_level() >= 2 || (sub_log_on() && (name.rfind("snd_hl_", 0) == 0 || g_known_stems.count(name) > 0))) {
        gowc::log("[sub] sound start handle=%08x name=%s known=%d\n", handle, name.c_str(),
                  int(g_known_stems.count(name) > 0));
    }
    if (g_known_stems.find(name) == g_known_stems.end()) return;

    g_tracks.erase(std::remove_if(g_tracks.begin(), g_tracks.end(),
                                  [handle](const Track& t) { return t.handle == handle; }),
                   g_tracks.end());
    Track tr;
    tr.handle = handle;
    tr.stem = name;
    tr.is_stream = false;
    tr.is_movie = false;
    tr.started = Clock::now();
    g_tracks.push_back(std::move(tr));
    if (g_tracks.size() > 8) g_tracks.erase(g_tracks.begin());
}

void on_audio_stop(uint32_t handle) {
    if (!handle) return;
    std::lock_guard lk(g_lock);
    g_tracks.erase(std::remove_if(g_tracks.begin(), g_tracks.end(),
                                  [handle](const Track& t) { return t.handle == handle; }),
                   g_tracks.end());
}

void on_movie_stop() {
    std::lock_guard lk(g_lock);
    g_tracks.erase(std::remove_if(g_tracks.begin(), g_tracks.end(),
                                  [](const Track& t) { return t.is_movie; }),
                   g_tracks.end());
}

bool active() {
    std::string bottom, top;
    return resolve_current(bottom, top);
}

void draw(ui::Canvas& c) {
    std::string bottom, top;
    if (!resolve_current(bottom, top)) return;
    if (!bottom.empty()) ui::subtitle_block(c, bottom.c_str(), false, 1.0f);
    if (!top.empty()) ui::subtitle_block(c, top.c_str(), true, 1.0f);
}

}  // namespace gowc::platform::subtitles
