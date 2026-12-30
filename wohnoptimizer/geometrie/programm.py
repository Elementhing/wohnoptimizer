"""Voreinstellungen für Raumbibliothek und Wohnungstypen (Planungswerte, keine gesetzlichen Vorgaben)."""
# Schlüssel: Name, min, Ziel, max (m²), Mindestbreite, Mindesttiefe (mm), Fenster (pflicht|gewuenscht|nein)
_R = [("wohnen","Wohnen",16,20,28,3000,3000,"pflicht"),("wohnen_essen","Wohnen / Essen",20,25,35,3200,3200,"pflicht"),
 ("schlafen","Schlafzimmer",12,14,16,2600,3000,"pflicht"),("kind","Kinderzimmer",10,12,14,2400,2800,"pflicht"),
 ("arbeiten","Arbeitszimmer",8,10,12,2200,2400,"pflicht"),("kueche","Separate Küche",7,9,12,1800,2400,"gewuenscht"),
 ("wohnkueche","Wohnküche",12,14,18,2600,2800,"pflicht"),("bad","Badezimmer",4,6,8,1700,2000,"gewuenscht"),
 ("duschbad","Duschbad",3,4,5,1300,1800,"nein"),("wc","Gäste-WC",1.5,2,3,900,1200,"nein"),
 ("abstell","Abstellraum",1.5,2,4,1000,1000,"nein"),("hwr","Hauswirtschaftsraum",3,4,6,1500,1500,"nein"),
 ("flur","Wohnungsflur",3,5,10,1200,1200,"nein"),("balkon","Balkon / Loggia",4,6,10,1500,1200,"nein"),
 ("ankleide","Ankleidezimmer",3,5,8,1500,1800,"nein"),("gast","Gästezimmer",8,10,12,2200,2600,"pflicht")]
ROOMS = {k: {"name":n,"min":a,"target":t,"max":b,"minWidth":w,"minDepth":d,"window":f,"active":True} for k,n,a,t,b,w,d,f in _R}

def _t(z, lo, mid, hi, rooms):
    return {"id":f"T{z}","name":f"{z}-Zimmer-Wohnung","zimmer":z,"min":lo,"target":mid,"max":hi,"count":0,"rooms":rooms}
TYPES = [
 _t(1,25,35,45,{"wohnen_essen":1,"duschbad":1}),
 _t(2,40,55,65,{"wohnen_essen":1,"schlafen":1,"bad":1,"abstell":1}),
 _t(3,55,70,85,{"wohnen_essen":1,"schlafen":1,"kind":1,"bad":1}),
 _t(4,70,85,105,{"wohnen_essen":1,"schlafen":1,"kind":2,"bad":1,"wc":1}),
 _t(5,85,105,125,{"wohnen_essen":1,"schlafen":1,"kind":3,"bad":1,"wc":1,"abstell":1}),
 _t(6,100,125,150,{"wohnen_essen":1,"schlafen":1,"kind":3,"arbeiten":1,"bad":1,"duschbad":1,"abstell":1}),
]
from .syntax import DEFAULT_SYNTAX
def _syntax():
    from .syntax import complete
    return complete(DEFAULT_SYNTAX, set(ROOMS)-{"balkon"})
DEFAULT_PROGRAM = {"rooms": ROOMS, "types": TYPES, "corridor": 1200, "syntax": _syntax()}
