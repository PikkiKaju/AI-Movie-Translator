from pathlib import Path
import json
import whisperx
import ctranslate2
import torch

class Transcriber:
    def __init__(self, 
        modelName: str = 'small.en', 
        device: str = 'auto', 
        computeType: str = 'int8', 
        language: str = 'en',
        batchSize: int = 4,
        threads: int = 4
    ):
        
        self.device = self._device(device) #urządzenie używane przez model: cpu, cuda...
        self.computeType = computeType # format wag i obliczeń: int8, float32, float16
        self.language = language # jezyk: en, pl, es, zh, de...
        self.batchSize = batchSize # liczba fragmentów audio przetwarzanej w jednej parii, ilość partii audio przesyłanych do modelu
        self.threads = threads # liczba wątków procesora (cpu) używanych przez model
        self.modelName = modelName # nazwa modelu: small.en, small, tiny, base.language...

        # model rozpoznawający mowę i zamienijący ją na tekst
        self.model = self._load_model()

        # model dopasowujący słowa do czasu nagrania - timestmapy
        # niepotrzebny ale dodatkowa opcja
        # self.alignModel, self.metadata = self._load_alignment_model()

    # zwracania odpowiedniego urządzenia do obliczenia
    def _device(self, device):
        if device in {'cuda', 'auto'}:
            if torch.cuda.is_available() and ctranslate2.get_cuda_device_count() > 0:
                return 'cuda'
            else:
                return 'cpu'
        return device

    # model do transkrybcji słów: -> model
    def _load_model(self):
        return whisperx.load_model(
            self.modelName,
            self.device,
            compute_type=self.computeType,
            language=self.language,
            threads=self.threads,
        )

    # model do timestampów słów: -> model
    def _load_alignment_model(self):
        return whisperx.load_align_model(
            language_code=self.language,
            device=self.device
        )

    # załaduj audio: ściezka do pliku -> surowe próbki dxwieku
    def load_audio(self, audioPath):
        if not Path(audioPath).is_file():
            raise ValueError("File is not file")
        if Path(audioPath).suffix != '.mp3':
            raise ValueError("File must be mp3")
        return whisperx.load_audio(audioPath)
    
    # transkrubuj: surowe próbki dzwieku, przyblizona długośc jednego chunku -> dict of sentences
    def transcribe(self, audio, chunkSize = 8):
        return (self.model.transcribe(
            audio,
            batch_size=self.batchSize,
            chunk_size = chunkSize
        )["segments"])

    # dodanie timestampów do transktybcji: surowe próbki dziweku, transkrybcja -> transkrybcja z timestampami
    def add_word_timestamps(self, audio, transcription):
        return whisperx.align(
            transcription,
            self.alignModel,
            self.metadata,
            audio,
            self.device
        )["segments"]

    # zapisanie: co zapisać, ściezka
    def save_result(self, output, path = "transcription.json"):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(output, f, ensure_ascii=False, indent=2)

    # def unload_models(self): ...
