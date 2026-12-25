// SuperMedo God of War Collection PC - PC feature: native 4K Unicode subtitles (.srt) for cutscenes & in-game dialogue.
#pragma once
#include <cstdint>

namespace gowc::platform::ui {
struct Canvas;
}

namespace gowc::platform::subtitles {

using StreamTimeFn = bool (*)(uint32_t handle, float* out_sec);
using SoundPlayingFn = bool (*)(uint32_t handle);

// Register audio query callbacks and game id (1 = GOW1, 2 = GOW2). Safe to call multiple times.
void set_audio_callbacks(int game_num, StreamTimeFn stream_time, SoundPlayingFn sound_playing);

// Audio hooks (called from SCREAM stream / sound_api, engine bank loaders, smpd_play, and movie_stop)
void register_bank_sound(const char* bank_name, int index, const char* sound_name);
void on_bank_sound_start(uint32_t handle, const char* bank_name, int index);
void on_stream_start(uint32_t handle, const char* filename);
void on_sound_start(uint32_t handle, const char* sound_name);
void on_audio_stop(uint32_t handle);
void on_movie_stop();

// Overlay hooks (called from pc_overlay.cpp on RSX thread)
bool active();
void draw(ui::Canvas& c);

}  // namespace gowc::platform::subtitles
