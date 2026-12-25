# -*- coding: utf-8 -*-
"""Transcreve (em ingles, com tempos por palavra) os .wav das cutscenes, na GPU, com faster-whisper.

Uso: python transcrever.py <pasta_com_wav_16k> <saida.json> [modelo] [nome1 nome2 ...] [--sem-vad]
Unica ferramenta do projeto que precisa de pacotes: pip install faster-whisper nvidia-cublas-cu12 nvidia-cudnn-cu12
"""
import glob
import json
import os
import site
import sys
import time
import wave

for base in site.getsitepackages() + [site.getusersitepackages()]:
    for d in glob.glob(os.path.join(base, 'nvidia', '*', 'bin')):
        os.add_dll_directory(d)
        os.environ['PATH'] = d + os.pathsep + os.environ['PATH']

import numpy  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

NOMES = ('Kratos, Athena, Ares, Zeus, Poseidon, Hades, Kronos, Gaia, Atlas, Prometheus, Typhon, Perseus, Theseus, '
         'Icarus, Lahkesis, Atropos, Clotho, Sisters of Fate, Rhodes, Colossus, Sparta, Olympus, Pandora, Pegasus.')


def ler(p):
    # mono 16 kHz s16, sem passar pelo PyAV (a versao 19 quebra o decode_audio do faster-whisper 1.2.1)
    with wave.open(p) as w:
        assert (w.getnchannels(), w.getframerate(), w.getsampwidth()) == (1, 16000, 2), p
        return numpy.frombuffer(w.readframes(w.getnframes()), numpy.int16).astype(numpy.float32) / 32768


def main():
    vad = '--sem-vad' not in sys.argv
    sys.argv = [a for a in sys.argv if a != '--sem-vad']
    pasta, saida = sys.argv[1:3]
    modelo = sys.argv[3] if len(sys.argv) > 3 else 'small.en'
    so = sys.argv[4:]
    t = time.time()
    m = WhisperModel(modelo, device='cuda', compute_type='int8')
    print('modelo pronto em %.1f s' % (time.time() - t), flush=True)
    res = {}
    for p in sorted(glob.glob(os.path.join(pasta, '*.wav'))):
        n = os.path.basename(p)[:-4]
        if so and n not in so:
            continue
        segs, info = m.transcribe(ler(p), language='en', beam_size=5, word_timestamps=True, vad_filter=vad,
                                  vad_parameters={'threshold': 0.3, 'min_silence_duration_ms': 400,
                                                  'speech_pad_ms': 250} if vad else None,
                                  condition_on_previous_text=False, initial_prompt=NOMES)
        res[n] = {'dur': round(info.duration, 2), 'seg': [
            {'a': round(s.start, 2), 'z': round(s.end, 2), 't': s.text.strip(), 'lp': round(s.avg_logprob, 2),
             'ns': round(s.no_speech_prob, 2),
             'w': [(round(w.start, 2), round(w.end, 2), w.word.strip(), round(w.probability, 2)) for w in s.words]}
            for s in segs]}
        with open(saida, 'w', encoding='utf-8') as f:
            json.dump(res, f, ensure_ascii=False)
    print('%d audios em %.1f s' % (len(res), time.time() - t))


if __name__ == '__main__':
    main()
