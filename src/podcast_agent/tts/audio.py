import lameenc


def pcm_to_mp3(pcm: bytes, sample_rate: int, bitrate: int = 64) -> bytes:
    """16-bit mono PCM to mp3."""
    enc = lameenc.Encoder()
    enc.set_bit_rate(bitrate)
    enc.set_in_sample_rate(sample_rate)
    enc.set_channels(1)
    enc.set_quality(2)
    return enc.encode(pcm) + enc.flush()
