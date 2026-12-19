"""Leitura/escrita de arquivos preservando codificação e fim de linha."""

from __future__ import annotations

import codecs
from dataclasses import dataclass
from pathlib import Path


@dataclass
class SourceText:
    text: str  # normalizado para '\n'
    encoding: str  # nome Python para escrita
    bom: bool
    eol: str  # '\r\n' ou '\n' (dominante no arquivo)


def decode_bytes(data: bytes, encoding: str | None = None) -> SourceText:
    bom = False
    if data.startswith(codecs.BOM_UTF8):
        bom, enc, body = True, "utf-8", data[3:]
    elif data.startswith(codecs.BOM_UTF16_LE) or data.startswith(codecs.BOM_UTF16_BE):
        bom, enc, body = True, "utf-16", data[2:]
        text = data.decode("utf-16")
        return _finish(text.lstrip("﻿"), enc, bom)
    else:
        enc, body = encoding or "", data
        if not enc:
            try:
                body.decode("utf-8")
                enc = "utf-8"
            except UnicodeDecodeError:
                enc = "cp1252"
    try:
        text = body.decode(enc)
    except (UnicodeDecodeError, LookupError):
        enc = "latin-1"
        text = body.decode(enc)
    return _finish(text, enc, bom)


def _finish(text: str, enc: str, bom: bool) -> SourceText:
    crlf = text.count("\r\n")
    lf = text.count("\n") - crlf
    eol = "\r\n" if crlf >= lf and crlf > 0 else ("\n" if lf > 0 else "\r\n")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return SourceText(text, enc, bom, eol)


def read_source(path: str | Path, encoding: str | None = None) -> SourceText:
    return decode_bytes(Path(path).read_bytes(), encoding)


def encode_text(text: str, src: SourceText, eol_option: str = "auto") -> bytes:
    eol = {"crlf": "\r\n", "lf": "\n"}.get(eol_option, src.eol)
    out = text.replace("\n", eol)
    if src.encoding == "utf-16":
        return codecs.BOM_UTF16_LE + out.encode("utf-16-le") if src.bom else out.encode("utf-16-le")
    try:
        data = out.encode(src.encoding)
    except UnicodeEncodeError:
        data = out.encode("utf-8")
        return codecs.BOM_UTF8 + data
    return (codecs.BOM_UTF8 + data) if src.bom else data


def write_source(path: str | Path, text: str, src: SourceText, eol_option: str = "auto") -> None:
    Path(path).write_bytes(encode_text(text, src, eol_option))
