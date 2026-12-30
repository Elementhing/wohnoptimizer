"""XML ohne DTD/Entities parsen (Schutz vor Entity-Angriffen), nur Standardbibliothek."""
import re
import xml.etree.ElementTree as ET

def parse_xml(text):
    if re.search(r"<!ENTITY", text, re.I): raise ValueError("SVG mit XML-Entities wird aus Sicherheitsgründen abgelehnt.")
    try: return ET.fromstring(text.lstrip("﻿").encode("utf-8"))
    except ET.ParseError as ex: raise ValueError(f"SVG nicht lesbar: {ex}")
