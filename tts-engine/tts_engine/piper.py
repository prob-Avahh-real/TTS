"""
Piper TTS Engine Module - Ultra-lightweight local TTS

Requires: piper-tts
Model Size: 25-60MB per voice
"""

import os
from typing import Optional, List, Tuple

from . import BaseTTSEngine


def resolve_piper_paths(
    model_path: Optional[str],
    config_path: Optional[str] = None,
) -> Tuple[str, Optional[str]]:
    """Return the configured Piper files.

    A missing model path is an error. The only relative lookup is the
    ``.json`` sidecar next to an already explicit ``.onnx`` path.
    """

    if not model_path:
        raise ValueError(
            "Piper model path is not configured. "
            "Pass model_path= or set TTS_PIPER_MODEL_PATH to the .onnx file."
        )
    if config_path:
        return model_path, config_path
    sibling = model_path + ".json"
    if os.path.isfile(sibling):
        return model_path, sibling
    return model_path, None


class PiperTTSEngine(BaseTTSEngine):
    """
    Piper TTS Engine - ultra-lightweight local synthesis.
    
    Best for: Edge devices, real-time synthesis, offline use.
    Model size: 25-60MB per voice.
    """
    
    # Backward compatibility attributes
    model_type = "piper"
    engine_type = "piper"
    
    def __init__(
        self,
        voice: Optional[str] = None,
        model_path: Optional[str] = None,
        config_path: Optional[str] = None,
    ):
        """
        Initialize Piper TTS Engine.

        Args:
            voice: Optional voice label. It is not a filename.
            model_path: Explicit .onnx file. Required before synthesis.
            config_path: Optional .onnx.json beside that model.
        """
        super().__init__("piper")

        try:
            from piper import PiperVoice
            self._PiperVoice = PiperVoice
        except ImportError as e:
            raise ImportError(
                "Piper TTS not installed. Run: pip install piper-tts"
            ) from e

        self.voice = voice
        self.model_path = model_path
        self.config_path = config_path
        print("✅ Piper TTS - ultra-lightweight (25-60MB), CPU real-time, offline")
        self._is_initialized = True
    
    def synthesize(
        self,
        text: str,
        output_path: str,
        voice: Optional[str] = None,
        language: str = "zh"
    ) -> str:
        """
        Synthesize speech using Piper TTS.
        
        Args:
            text: Text to synthesize
            output_path: Output audio file path
            voice: Voice model name (defaults to constructor value)
            language: Language code for voice selection fallback
            
        Returns:
            Path to generated audio file
        """
        return self._synthesize_piper(text, output_path, voice, language)
    
    def _synthesize_piper(
        self,
        text: str,
        output_path: str,
        voice: Optional[str] = None,
        language: str = "zh"
    ) -> str:
        """
        Synthesize speech using Piper TTS.
        
        Args:
            text: Text to synthesize
            output_path: Output audio file path
            voice: Voice model name (defaults to constructor value)
            language: Language code for voice selection fallback
            
        Returns:
            Path to generated audio file
        """
        # ``voice`` and ``language`` select a configured model; they are not filenames.
        _ = (voice, language)
        model_path, config_path = resolve_piper_paths(self.model_path, self.config_path)
        voice_model = self._PiperVoice.load(model_path, config_path=config_path)
        
        # Ensure output directory exists
        output_dir = os.path.dirname(output_path)
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
        
        # Synthesize
        with open(output_path, "wb") as f:
            voice_model.synthesize(text, f)
        
        print(f"Piper TTS synthesis complete: {output_path}")
        return output_path
    
    def list_voices(self, language: str = "zh") -> List[str]:
        """
        List available voices.
        
        Note: This returns known voices. Actual availability depends
        on downloaded model files.
        """
        known_voices = [
            "zh_CN-xiaoyan-medium",
            "en_US-lessac-medium",
            "en_US-amy-medium",
        ]
        
        # Filter by language prefix
        return [v for v in known_voices if v.startswith(language)]
