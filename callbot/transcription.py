from pathlib import Path

from .config import Settings


class Transcriber:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._models = None

    def load(self) -> None:
        if self._models is not None:
            return

        import gigaam
        import torch

        settings = self.settings
        torch.set_num_threads(settings.cpu_threads)
        cache_dir = str(settings.model_cache_dir)
        asr = gigaam.load_model("v4_rnnt", device="cpu", download_root=cache_dir)
        vad = gigaam.load_model("vad", device="cpu", download_root=cache_dir)
        self._models = asr, vad

    def transcribe(self, path: Path) -> str:
        self.load()
        asr, vad_model = self._models

        def speech_probabilities(audio):
            return vad_model.speech_probs(audio, batch_size=32).detach().cpu().numpy()

        result = asr.transcribe_longform(str(path), vad=speech_probabilities)
        transcript = result["e2e"].text.strip()
        return transcript or "🔇 Не удалось распознать речь в записи."
