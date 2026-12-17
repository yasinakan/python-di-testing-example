"""Testlerde kullanılan örnek input file XML'leri (unit ve entegrasyon ortak)."""

from __future__ import annotations


def input_file_xml(
    temperature: str = "180", pressure: str = "5", status: str = "draft", name: str = "R-1"
) -> str:
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        f'<input_file name="{name}">\n'
        "  <!-- operatör notu -->\n"
        f"  <temperature>{temperature}</temperature>\n"
        f"  <pressure>{pressure}</pressure>\n"
        f"  <status>{status}</status>\n"
        "</input_file>\n"
    )
