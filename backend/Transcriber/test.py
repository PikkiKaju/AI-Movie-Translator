from Transcriber import Transcriber
import time

file = "backend\\Transcriber\\test1.mp3" #path

print("Ładowanie modelu...")
start = time.perf_counter()
totalStart = time.perf_counter()

transcriber = Transcriber()
print(f"model załadowany w {time.perf_counter() - start} sekund")

audio = transcriber.load_audio(file)
print(f"audio wczytane w {time.perf_counter() - start} sekund")

transcription = transcriber.transcribe(audio)
print(f"transkrypcja zakończona w {time.perf_counter() - start} sekund")

# można pominąć ponieważ z transcribe, jesteśmy w stanie dostać fajne timestampy.
# więc nie ma konieczności wgrywania kolejnego modelu
# transcriptionWithTimestamps = transcriber.add_word_timestamps(audio, transcription)

transcriber.save_result(transcription, "backend\\Transcriber\\transcription.json")

## 2 próba z tym samym plikiem
file = "backend\\Transcriber\\test1.mp3" #path

audio = transcriber.load_audio(file)
print(f"audio wczytane w {time.perf_counter() - start} sekund")

transcription = transcriber.transcribe(audio)
print(f"transkrypcja zakończona w {time.perf_counter() - start} sekund")

transcriber.save_result(transcription, "backend\\Transcriber\\transcription2.json")