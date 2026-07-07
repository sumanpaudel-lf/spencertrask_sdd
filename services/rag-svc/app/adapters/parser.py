import asyncio
import tempfile

from liteparse import LiteParse

# LiteParse — local OSS PDF parser (no API key, no cloud). Reconstructs markdown
# (headings, tables, lists) from spatial layout. https://github.com/run-llama/liteparse


class LiteParseParser:
    name = "liteparse"

    def __init__(self, output_format: str = "markdown") -> None:
        self._parser = LiteParse(output_format=output_format)

    def _parse_bytes(self, data: bytes, suffix: str) -> str:
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as fh:
            fh.write(data)
            fh.flush()
            return self._parser.parse(fh.name).text

    async def parse(self, data: bytes, filename: str) -> str:
        suffix = "." + filename.rsplit(".", 1)[-1] if "." in filename else ".pdf"
        return await asyncio.to_thread(self._parse_bytes, data, suffix)
