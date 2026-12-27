"""Words in other languages. English is the source: a sentence missing here stays in English.

TERRARIUM_LANG=it writes the diary, the notifications and /api/summary in Italian, and asks the
pages to use Italian too (a browser without it follows its own language). The JSON field names and
codes (status, weather...) never change.
"""
from __future__ import annotations

LANGS = ("en", "it")

IT = {
    # health: what is wrong
    "not answering ({error})": "non risponde ({error})",
    "no answer": "nessuna risposta",
    "{name} is unhealthy{extra}": "{name} non sta bene{extra}",
    "{name} stopped unexpectedly{extra}": "{name} si è fermato all'improvviso{extra}",
    "{name} should be running and is stopped{extra}": "{name} dovrebbe essere acceso ed è fermo{extra}",
    "{name} does not answer": "{name} non risponde",
    "the certificate of {name} is not valid: {why}": "il certificato di {name} non è valido: {why}",
    "the certificate of {name} has expired": "il certificato di {name} è scaduto",
    "the certificate of {name} expires today": "il certificato di {name} scade oggi",
    "the certificate of {name} expires in 1 day": "il certificato di {name} scade domani",
    "the certificate of {name} expires in {n} days": "il certificato di {name} scade tra {n} giorni",
    "the disk is {pct} full{free}": "il disco è pieno al {pct}{free}",
    " ({free} free)": " ({free} liberi)",
    "memory is {pct} used": "la memoria è usata al {pct}",
    "CPU storm: {pct}{load}": "tempesta di CPU: {pct}{load}",
    ", load {load} on {cores} cores": ", carico {load} su {cores} core",
    "1 security update waiting": "1 aggiornamento di sicurezza in attesa",
    "{n} security updates waiting": "{n} aggiornamenti di sicurezza in attesa",
    "a reboot is required{why}": "serve un riavvio{why}",
    "its data source does not answer": "la sua fonte dei dati non risponde",
    # health: the greenhouse order
    "Not answering": "Non risponde", "No data": "Nessun dato", "Needs you": "Ha bisogno di te",
    "Have a look": "Dai un'occhiata", "All fine": "Tutto bene",
    "the data source does not answer": "la fonte dei dati non risponde",
    "{n} stopped unexpectedly": "{n} fermi all'improvviso", "1 stopped unexpectedly": "1 fermo all'improvviso",
    "{n} unhealthy": "{n} non stanno bene", "1 unhealthy": "1 non sta bene",
    "1 site down": "1 sito giù", "{n} sites down": "{n} siti giù",
    "1 certificate expiring": "1 certificato in scadenza", "{n} certificates expiring": "{n} certificati in scadenza",
    "disk {pct}": "disco {pct}", "memory {pct}": "memoria {pct}", "CPU storm": "tempesta di CPU",
    "1 security update": "1 aggiornamento di sicurezza", "{n} security updates": "{n} aggiornamenti di sicurezza",
    "reboot waiting": "riavvio in attesa", "reboot waiting {d} d": "riavvio in attesa da {d} g",
    "Everything is growing.": "Tutto cresce.",
    # alerts: fine again
    "answers again": "risponde di nuovo", "answers again (silent for {ago})": "risponde di nuovo (in silenzio per {ago})",
    "its data source answers again": "la sua fonte dei dati risponde di nuovo",
    "{name} is gone from the garden": "{name} non è più nel giardino",
    "{name} is healthy again": "{name} sta di nuovo bene",
    "{name} is running again": "{name} è di nuovo acceso",
    "{name} is stopped on purpose again": "{name} ora è fermo di proposito",
    "{name} answers again": "{name} risponde di nuovo",
    "{name} is no longer checked": "{name} non viene più controllato",
    "the certificate of {name} is fine again": "il certificato di {name} è di nuovo a posto",
    "the certificate of {name} is fine again ({days} days left)": "il certificato di {name} è di nuovo a posto (mancano {days} giorni)",
    "the disk is down to {pct}": "il disco è sceso al {pct}",
    "memory is down to {pct}": "la memoria è scesa al {pct}",
    "the storm is over (CPU {pct})": "la tempesta è passata (CPU {pct})",
    "no security updates are waiting any more": "non ci sono più aggiornamenti di sicurezza in attesa",
    "the reboot sign is gone": "il cartello del riavvio non c'è più",
    "fine again": "di nuovo a posto",
    "{m} min": "{m} min", "{h} h": "{h} h", "{d} days": "{d} giorni",
    "Terrarium · {where}: ": "Terrarium · {where}: ", "{n} gardens": "{n} giardini",
    "{n} new": "{n} nuovi", "{n} fine again": "{n} di nuovo a posto", "… and {n} more": "… e altri {n}",
    # the test message
    "{name}: Terrarium can reach you": "{name}: Terrarium riesce a scriverti",
    "This is a test message. From now on the garden tells you here when something goes wrong, and when it is fine again.":
        "Questo è un messaggio di prova. D'ora in poi il giardino ti scrive qui quando qualcosa va storto, "
        "e quando torna tutto a posto.",
}

TABLES = {"it": IT}


def t(lang: str | None, text: str, **kw) -> str:
    """``text`` in ``lang`` (English if there is no translation), with {placeholders} filled in."""
    out = TABLES.get(lang or "en", {}).get(text, text)
    return out.format(**kw) if kw else out


def pick(env) -> str | None:
    """TERRARIUM_LANG, if it names a language we have; None lets every browser use its own."""
    lang = (env.get("TERRARIUM_LANG") or "").strip().lower()[:2]
    return lang if lang in LANGS else None
