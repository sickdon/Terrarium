/*! Terrarium — words in other languages. MIT License. */
// Load it before terrarium.js and greenhouse.js; without it the pages stay in English.
// English is the source: TerrariumI18n("it") returns tr(), which turns an English sentence into
// Italian. "{n}" in a key matches any text, which is translated too and put back in its place.
// A sentence missing here stays in English. The language comes from #lang=, then from the server
// (TERRARIUM_LANG), then from the browser.
(() => {
  "use strict";
  const IT = {
    // ---------------------------------------------------------------- the page
    "This server, drawn as a garden. Everything alive in it comes from live metrics.": "Questo server, disegnato come un giardino. Tutto ciò che vi è vivo viene da metriche reali.",
    "Loading the garden… (it needs JavaScript)": "Il giardino si sta svegliando… (serve JavaScript)",
    "← All gardens": "← Tutti i giardini",
    "How to read the garden": "Come leggere il giardino",
    "The diary": "Il diario",
    "Plants": "Piante", "Flowers": "Fiori", "Sky": "Cielo", "Windsock and wind": "Manica a vento e vento", "Mist": "Nebbia",
    "Pond": "Stagno", "Butterflies": "Farfalle", "Weeds": "Erbacce", "Snails": "Lumache", "Bees": "Api", "Seasons": "Stagioni",
    "Time slider": "Moviola",
    "One per container, in the planter of its Compose project; on Proxmox one per VM or LXC container, in the planter of its pool. Every plant of a species looks the same: tulips are red, roses pink, daisies white, sunflowers yellow, lavender purple, hydrangeas blue, cacti flower magenta.":
      "Una per container, nella fioriera del suo progetto Compose; su Proxmox una per VM o container LXC, nella fioriera del suo pool. Tutte le piante di una specie sono uguali: i tulipani rossi, le rose rosa, le margherite bianche, i girasoli gialli, la lavanda viola, le ortensie blu, i fiori dei cactus magenta.",
    "Open flower = healthy · coloured bud = running without a healthcheck · grey petals and ⚠ = unhealthy · brown, bent and ✖ = stopped unexpectedly · pale bud and z = stopped on purpose or a finished one-off job.":
      "Fiore aperto = sano · bocciolo colorato = acceso senza healthcheck · petali grigi e ⚠ = non sta bene · marrone, piegato e ✖ = fermo all'improvviso · bocciolo pallido e z = fermo di proposito, o un job finito bene.",
    "CPU: sun, then clouds, rain and a storm when the load is above 1.5× the cores (in winter a snowstorm). Sun, moon phase and night are the real ones where the server is.":
      "CPU: sole, poi nuvole, pioggia e tempesta quando il carico supera 1,5 volte i core (d'inverno una tormenta di neve). Sole, fase della luna e notte sono quelli veri di dove si trova il server.",
    "Network traffic (in + out). The windsock hangs when the network is quiet and stands straight out when it is busy: one more stripe for every ten times the traffic (1 KB/s, 10 KB/s, 100 KB/s, 1 MB/s, 10 MB/s). White wind lines cross the garden from left to right, more and faster with more traffic.":
      "Traffico di rete (in entrata + in uscita). La manica a vento pende quando la rete è tranquilla e si tende quando è intensa: una striscia in più ogni dieci volte il traffico (1 KB/s, 10 KB/s, 100 KB/s, 1 MB/s, 10 MB/s). Linee di vento bianche attraversano il giardino da sinistra a destra, più numerose e veloci con più traffico.",
    "Memory: from 75% used, mist settles behind the planters, thicker towards 100%. No mist = memory is fine.":
      "Memoria: dal 75% in su la nebbia si posa dietro le fioriere, più fitta verso il 100%. Niente nebbia = la memoria va bene.",
    "Disk usage: the fuller the disk, the higher the water. Over 80% it overflows.":
      "Uso del disco: più il disco è pieno, più l'acqua è alta. Oltre l'80% trabocca.",
    "One per website that answers, fireflies at night. A grey one on the path is a site that is down. Autumn-coloured wings (yellow and brown; an amber firefly at night): its https certificate expires within 14 days, or is not valid.":
      "Una per ogni sito che risponde, lucciole di notte. Una grigia sul sentiero è un sito giù. Ali color autunno (gialle e marroni; una lucciola ambra di notte): il suo certificato https scade entro 14 giorni, o non è valido.",
    "One for every four pending package updates; purple thistles are security updates. A sign appears when a reboot is required.":
      "Una ogni quattro aggiornamenti in attesa; i cardi viola sono aggiornamenti di sicurezza. Quando serve un riavvio compare un cartello.",
    "Containers outside any project: test runs and one-off docker run.": "Container fuori da ogni progetto: test e docker run usa e getta.",
    "A bee visits a plant created less than a day ago: a deploy, or a container that was recreated. They sleep at night.":
      "Un'ape visita una pianta creata meno di un giorno fa: un deploy, o un container ricreato. Di notte dormono.",
    "Snow on the ground in winter, blossom in spring, falling leaves in autumn: the real season where the server is, scenery only. The sky is always the CPU: in winter too it rains, and the storm becomes a snowstorm.":
      "Neve per terra d'inverno, fiori in primavera, foglie che cadono in autunno: la stagione vera di dove si trova il server, solo paesaggio. Il cielo è sempre la CPU: anche d'inverno piove, e la tempesta diventa una tormenta di neve.",
    "Under the garden: drag it back to see the garden as it was in the last 24 hours (sky, weather, plants, sites), or press ▶ to watch the day go by.":
      "Sotto il giardino: trascinala indietro per vedere il giardino com'era nelle ultime 24 ore (cielo, tempo, piante, siti), o premi ▶ per veder scorrere la giornata.",
    "Every night the server writes a page about the day that just ended. On a wall screen or an old tablet, add #kiosk to the address.":
      "Ogni notte il server scrive una pagina sulla giornata appena finita. Su uno schermo a parete o un vecchio tablet, aggiungi #kiosk all'indirizzo.",
    "Greenhouse": "Serra",
    "Every server is a garden. The ones that need you come first; open one to see it whole.":
      "Ogni server è un giardino. Prima quelli che hanno bisogno di te; aprine uno per vederlo intero.",
    "Opening the greenhouse… (it needs JavaScript)": "Apro la serra… (serve JavaScript)",
    // ---------------------------------------------------------------- the garden: indicators
    "Weather": "Tempo", "CPU": "CPU", "Load": "Carico", "Memory": "Memoria", "Disk": "Disco", "Network": "Rete",
    "Sites": "Siti", "Containers": "Container", "Guests": "Ospiti", "Updates": "Aggiornamenti", "Status": "Stato",
    "sky": "cielo", "clouds · rain": "nuvole · pioggia", "storm": "tempesta", "mist": "nebbia", "pond": "stagno",
    "wind": "vento", "butterflies": "farfalle", "plants": "piante", "weeds": "erbacce",
    "No data": "Nessun dato", "the data source does not answer": "la fonte dei dati non risponde",
    "1 core": "1 core", "{n} cores": "{n} core", "{n} cores = 100%": "{n} core = 100%",
    "{a} free of {b}": "{a} liberi su {b}", "in + out": "entrata + uscita",
    "{a}/{b} up": "{a}/{b} su", "{n} down": "{n} giù", "all answering": "rispondono tutti",
    "1 certificate expiring": "1 certificato in scadenza", "{n} certificates expiring": "{n} certificati in scadenza",
    "{n} need attention": "{n} da guardare", "{n} healthy": "{n} sani", "{a} · {n} not drawn": "{a} · {n} non disegnati",
    "{n} security": "{n} di sicurezza", "reboot needed": "riavvio necessario", "reboot needed · {d} d": "riavvio necessario · {d} g",
    // weather names
    "Sunny": "Sereno", "Clear sky": "Cielo limpido", "Clear night": "Notte serena", "Breezy": "Ventilato",
    "Cloudy": "Nuvoloso", "Rainy": "Pioggia", "Stormy": "Tempesta", "Snowstorm": "Tormenta di neve",
    "sunny": "sereno", "clear sky": "cielo limpido", "clear night": "notte serena", "breezy": "ventilato",
    "cloudy": "nuvoloso", "rainy": "pioggia", "stormy": "tempesta", "snowstorm": "tormenta di neve", "unknown": "sconosciuto",
    "Clear sky: the CPU is almost idle": "Cielo limpido: la CPU è quasi a riposo",
    "Breezy: light work": "Ventilato: lavoro leggero",
    "Cloudy: the CPU is busy": "Nuvoloso: la CPU è occupata",
    "Rainy: the CPU is working hard": "Pioggia: la CPU lavora sodo",
    "Storm: the CPU is saturated or the load is above the cores": "Tempesta: la CPU è satura o il carico supera i core",
    // statuses
    "Healthy": "Sana", "Running": "Accesa", "Starting": "Si avvia", "Unhealthy": "Non sta bene", "Stopped": "Ferma", "Dormant": "Dormiente",
    "Healthy: the healthcheck passes": "Sana: l'healthcheck passa",
    "Running, without a healthcheck": "Accesa, senza healthcheck",
    "Starting: the healthcheck has not passed yet": "Si avvia: l'healthcheck non è ancora passato",
    "Unhealthy: the healthcheck fails": "Non sta bene: l'healthcheck fallisce",
    "Stopped unexpectedly": "Ferma all'improvviso",
    "Stopped on purpose, or a one-off job that finished well": "Ferma di proposito, o un job finito bene",
    // ---------------------------------------------------------------- the garden: cards
    "Garden bed": "Aiuola", "Age": "Età", "Restarts": "Riavvii", "Image": "Immagine", "Guest": "Ospite",
    "Docker says": "Docker dice", "Proxmox says": "Proxmox dice", "Drawn as": "Disegnata come", "At": "Alle",
    "daisy": "margherita", "tulip": "tulipano", "sunflower": "girasole", "rose": "rosa", "lavender": "lavanda",
    "hydrangea": "ortensia", "cactus": "cactus",
    "{a} A bee is visiting: it was created less than a day ago (a deploy, or the container was recreated).":
      "{a} Un'ape la sta visitando: è stata creata meno di un giorno fa (un deploy, o il container è stato ricreato).",
    "{n} hours": "{n} ore", "{n} days": "{n} giorni", "1 hour": "1 ora",
    "Proxmox · 1 guest": "Proxmox · 1 ospite", "Proxmox · {n} guests": "Proxmox · {n} ospiti",
    "Proxmox pool · 1 guest": "Pool Proxmox · 1 ospite", "Proxmox pool · {n} guests": "Pool Proxmox · {n} ospiti",
    "Compose project · 1 container": "Progetto Compose · 1 container", "Compose project · {n} containers": "Progetto Compose · {n} container",
    "Virtual machines": "Macchine virtuali", "LXC containers": "Container LXC", "All fine": "Tutto bene",
    "Disk usage is not available.": "L'uso del disco non è disponibile.", "Pond = disk": "Stagno = disco", "{p} used": "{p} usato",
    "Free": "Liberi", "Size": "Dimensione",
    "Over 80%: the pond is overflowing. Time to clean up images and caches.": "Oltre l'80%: lo stagno trabocca. È ora di pulire immagini e cache.",
    "The water level follows the disk usage of /.": "Il livello dell'acqua segue l'uso del disco di /.",
    "New moon": "Luna nuova", "Waxing crescent": "Luna crescente", "First quarter": "Primo quarto", "Waxing gibbous": "Gibbosa crescente",
    "Full moon": "Luna piena", "Waning gibbous": "Gibbosa calante", "Last quarter": "Ultimo quarto", "Waning crescent": "Luna calante",
    "The real moon, where the server is": "La luna vera, dove si trova il server", "Illuminated": "Illuminata",
    "The sun": "Il sole", "Real position where the server is": "Posizione vera dove si trova il server", "Elevation": "Altezza",
    "Sunrise": "Alba", "Sunset": "Tramonto", "CPU data is not available.": "I dati della CPU non sono disponibili.",
    "{a} In winter the storm is a snowstorm.": "{a} D'inverno la tempesta è una tormenta di neve.",
    "Full screen": "Schermo intero", "Exit full screen": "Esci dallo schermo intero",
    "Sky = CPU": "Cielo = CPU", "Load (1/5/15 min)": "Carico (1/5/15 min)", "Cores": "Core", "Season": "Stagione",
    "Winter: scenery from the date, not a metric": "Inverno: paesaggio dalla data, non una metrica",
    "Spring: scenery from the date, not a metric": "Primavera: paesaggio dalla data, non una metrica",
    "Summer: scenery from the date, not a metric": "Estate: paesaggio dalla data, non una metrica",
    "Autumn: scenery from the date, not a metric": "Autunno: paesaggio dalla data, non una metrica",
    "Windsock = network": "Manica a vento = rete", "Level": "Livello", "{n} of 5 stripes": "{n} strisce su 5", "Scale": "Scala",
    "each stripe = ten times the traffic": "ogni striscia = dieci volte il traffico",
    "Limp when the network is quiet, straight out when it is busy. The white lines are the same wind: more and faster with more traffic.":
      "Floscia quando la rete è tranquilla, tesa quando è intensa. Le linee bianche sono lo stesso vento: più numerose e veloci con più traffico.",
    "Garden": "Giardino", "Host data is not available.": "I dati del server non sono disponibili.",
    "Air = memory and network": "Aria = memoria e rete", "Swap": "Swap", "Uptime": "Acceso da",
    "Network = the windsock and the wind lines. Memory = mist behind the planters, from 75% used, thicker towards 100%.":
      "Rete = la manica a vento e le linee del vento. Memoria = nebbia dietro le fioriere, dal 75% in su, più fitta verso il 100%.",
    "Response time": "Tempo di risposta", "Certificate": "Certificato", "not valid: {why}": "non valido: {why}", "expired": "scaduto",
    "expires in 1 day": "scade domani", "expires in {n} days": "scade tra {n} giorni",
    "A grey butterfly on the path: the site does not answer.": "Una farfalla grigia sul sentiero: il sito non risponde.",
    "Autumn-coloured wings (an amber firefly at night): its certificate expires soon, or is not valid. Renew it.":
      "Ali color autunno (una lucciola ambra di notte): il suo certificato scade presto, o non è valido. Rinnovalo.",
    "A butterfly by day, a firefly by night.": "Una farfalla di giorno, una lucciola di notte.",
    "Website check": "Controllo del sito", "Down": "Giù", "Up": "Su",
    "Thistle = security update": "Cardo = aggiornamento di sicurezza", "Weed = pending updates": "Erbaccia = aggiornamenti in attesa",
    "{n} pending": "{n} in attesa", "Security updates": "Aggiornamenti di sicurezza",
    "{a} weed (1 per 4 updates) + {b} thistle": "{a} erbaccia (1 ogni 4 aggiornamenti) + {b} cardo",
    "{a} weed (1 per 4 updates) + {b} thistles": "{a} erbaccia (1 ogni 4 aggiornamenti) + {b} cardi",
    "{a} weeds (1 per 4 updates) + {b} thistle": "{a} erbacce (1 ogni 4 aggiornamenti) + {b} cardo",
    "{a} weeds (1 per 4 updates) + {b} thistles": "{a} erbacce (1 ogni 4 aggiornamenti) + {b} cardi",
    "Reboot required": "Serve un riavvio", "pending": "in attesa", "30+ days": "30+ giorni", "Why": "Perché",
    "Installed updates (often a new kernel) wait for a reboot. The sign goes away after it.":
      "Gli aggiornamenti installati (spesso un nuovo kernel) aspettano un riavvio. Dopo, il cartello sparisce.",
    "Snail = a container outside any project": "Lumaca = un container fuori da ogni progetto",
    "One-off containers, test runs and plain docker run.": "Container usa e getta, test e semplici docker run.",
    // ---------------------------------------------------------------- the garden: captions and notices
    "Animated garden drawn from the server metrics. Hover or tap anything to see what it means.":
      "Giardino animato disegnato dalle metriche del server. Passa sopra o tocca qualunque cosa per sapere cosa significa.",
    "Waking the garden up…": "Il giardino si sta svegliando…",
    "The data source does not answer: the garden is in the dark.": "La fonte dei dati non risponde: il giardino è al buio.",
    "{t} · swipe ↔ · tap anything": "{t} · scorri ↔ · tocca qualunque cosa", "{t} · tap anything": "{t} · tocca qualunque cosa",
    "Updated {t} · scroll ↔ for the whole garden · hover or tap anything": "Aggiornato alle {t} · scorri ↔ per tutto il giardino · passa sopra o tocca qualunque cosa",
    "Updated {t} · hover or tap anything": "Aggiornato alle {t} · passa sopra o tocca qualunque cosa",
    "⏪ {t} · the garden as it was": "⏪ {t} · il giardino com'era",
    "yesterday {t}": "ieri {t}",
    "The token in the address is not the right one.": "Il token nell'indirizzo non è quello giusto.",
    "This Terrarium is protected: open it with #token=… at the end of the address.": "Questo Terrarium è protetto: aprilo con #token=… in fondo all'indirizzo.",
    "Session expired: reload the page to wake the garden up.": "Sessione scaduta: ricarica la pagina per svegliare il giardino.",
    "Session expired: reload the page.": "Sessione scaduta: ricarica la pagina.",
    "Refresh failed: retrying in a minute.": "Aggiornamento non riuscito: riprovo tra un minuto.",
    "This server has not answered{a}. What you see is the last known state.": "Questo server non risponde{a}. Quello che vedi è l'ultimo stato noto.",
    "This server has not answered{a}. There is nothing to show yet.": "Questo server non risponde{a}. Non c'è ancora niente da mostrare.",
    " since {t}": " dalle {t}", " since {t} ({e})": " dalle {t} ({e})", " ({e})": " ({e})",
    "The first page will appear after the first night.": "La prima pagina arriverà dopo la prima notte.",
    "Live": "Adesso", "● Live": "● Adesso", "Play the last 24 hours": "Riproduci le ultime 24 ore",
    "Time: drag back to see the garden as it was": "Tempo: trascina indietro per vedere il giardino com'era",
    // ---------------------------------------------------------------- the greenhouse
    "Not answering": "Non risponde", "Needs you": "Ha bisogno di te", "Have a look": "Dai un'occhiata",
    "no answer": "nessuna risposta", "{a} · for {b}": "{a} · da {b}", "{n} min": "{n} min", "{n} h": "{n} h",
    "{n} stopped unexpectedly": "{n} fermi all'improvviso", "{n} unhealthy": "{n} non stanno bene",
    "1 site down": "1 sito giù", "{n} sites down": "{n} siti giù", "disk {p}": "disco {p}", "memory {p}": "memoria {p}",
    "CPU storm": "tempesta di CPU", "1 security update": "1 aggiornamento di sicurezza", "{n} security updates": "{n} aggiornamenti di sicurezza",
    "reboot waiting": "riavvio in attesa", "reboot waiting {d} d": "riavvio in attesa da {d} g",
    "Everything is growing.": "Tutto cresce.", "RAM": "RAM",
    "Proxmox node": "Nodo Proxmox", "remote": "remoto", "this server": "questo server", "{k} · updated {t}": "{k} · aggiornato alle {t}",
    "1 garden": "1 giardino", "{n} gardens": "{n} giardini", "1 needs you": "1 ha bisogno di te", "{n} need you": "{n} hanno bisogno di te",
    "{n} worth a look": "{n} da guardare", "all fine": "tutto bene", "updated {t}": "aggiornato alle {t}",
    "Greenhouse · Terrarium": "Serra · Terrarium", "({n}) Greenhouse · Terrarium": "({n}) Serra · Terrarium",
    "connection refused: is Terrarium running there?": "connessione rifiutata: Terrarium è acceso lì?",
    "no answer (timed out)": "nessuna risposta (tempo scaduto)", "unknown host name": "nome del server sconosciuto",
    "its HTTPS certificate is not valid": "il suo certificato HTTPS non è valido", "the token was refused": "il token è stato rifiutato",
    "the node is offline": "il nodo è spento",
    // the online demo
    "A demo with made-up servers: the numbers do not change, the sky and the seasons are real.":
      "Una demo con server inventati: i numeri non cambiano, il cielo e le stagioni sono veri.",
    "Install Terrarium": "Installa Terrarium", "to see yours.": "per vedere i tuoi.",
    "Try #kiosk at the end of the address, and the time slider under a garden.": "Prova #kiosk in fondo all'indirizzo, e la moviola sotto un giardino.",
    // singulars, before the general sentences
    "1 stopped unexpectedly": "1 fermo all'improvviso", "1 unhealthy": "1 non sta bene", "1 healthy": "1 sana",
    // the most general patterns last: the specific ones above win
    "{a} of {b}": "{a} di {b}",
  };
  const TABLES = { it: IT };
  const ready = {};
  const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  function compile(table) {
    const exact = {}, patterns = [];
    Object.keys(table).forEach((k) => {
      if (k.indexOf("{") < 0) { exact[k] = table[k]; return; }
      const names = [];
      const re = new RegExp("^" + esc(k).replace(/\\\{(\w+)\\\}/g, (m, n) => { names.push(n); return "([\\s\\S]+?)"; }) + "$");
      patterns.push([re, names, table[k]]);
    });
    return { exact, patterns };
  }
  function make(lang) {
    const table = TABLES[lang];
    if (!table) return (s) => s;
    const c = ready[lang] || (ready[lang] = compile(table));
    const tr = (s, depth) => {
      if (s == null || s === "" || typeof s !== "string") return s;
      if (Object.prototype.hasOwnProperty.call(c.exact, s)) return c.exact[s];
      if ((depth || 0) > 3) return s;
      for (let i = 0; i < c.patterns.length; i++) {
        const [re, names, out] = c.patterns[i];
        const m = re.exec(s);
        if (m) return names.reduce((o, n, j) => o.split("{" + n + "}").join(tr(m[j + 1], (depth || 0) + 1)), out);
      }
      return s;
    };
    return (s) => tr(s, 0);
  }
  // the language: #lang=, then the server's, then the browser's (only languages we have)
  function pick(fromServer) {
    const opt = (/(?:^#|[#&])lang=([a-z]{2})/.exec(location.hash) || [])[1];
    const nav = ((navigator.languages && navigator.languages[0]) || navigator.language || "en").slice(0, 2).toLowerCase();
    for (const l of [opt, fromServer, nav]) if (l && (l === "en" || TABLES[l])) return l;
    return "en";
  }
  // static text of the page: elements with data-tr get the translation of their English text
  function page(tr) {
    document.querySelectorAll("[data-tr]").forEach((e) => {
      if (!e.dataset.en) e.dataset.en = e.textContent.replace(/\s+/g, " ").trim();
      const to = tr(e.dataset.en);
      if (to !== e.dataset.en) e.textContent = to;
    });
  }
  window.TerrariumI18n = { make, pick, page, langs: ["en"].concat(Object.keys(TABLES)) };
})();
