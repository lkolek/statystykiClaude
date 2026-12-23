import { czas, data, el, liczba, ranking, slupki, tabela, zmiana } from './wykresy.js';

const $ = (id) => document.getElementById(id);

// ---------------------------------------------------------------- stan widoku (cały w adresie strony)

const WIDOKI = {
    przeglad: 'Przegląd', narzedzia: 'Narzędzia i MCP', modele: 'Modele', sesje: 'Repozytoria i sesje',
    skille: 'Skille i pluginy', dostepnosc: 'MCP nieużywane',
};
const OKRESY = {
    dzis: 'Dziś', tydzien: 'Ten tydzień', '7dni': 'Ostatnie 7 dni', 'tydzien-1': 'Poprzedni tydzień',
    miesiac: 'Ten miesiąc', '30dni': 'Ostatnie 30 dni', 'miesiac-1': 'Poprzedni miesiąc', rok: 'Ten rok',
    'rok-1': 'Poprzedni rok', poczatek: 'Od początku',
    wlasny: 'Własny zakres…',
};
const POROWNANIA = { poprzedni: 'Poprzedni okres', brak: 'Bez porównania', wskazany: 'Wskazany okres…' };
const FILTRY = {
    repo: 'Repozytorium', model: 'Model', effort: 'Siła działania', serwer: 'Serwer MCP', narzedzie: 'Narzędzie',
    skill: 'Skill', szczegol: 'Dotyczy', rodzaj: 'Rodzaj pracy', program: 'Program', sesja: 'Sesja', wzorzec: 'Błąd',
};
const W_LISTACH = ['repo', 'model', 'effort', 'serwer', 'narzedzie', 'skill'];
// Wcześniejsze transkrypty Claude Code w większości już skasował.
const PELNE_DANE_OD = new Date(2026, 7, 1);

let stan = zAdresu();
let listy = {};
let etykietySesji = {};
let najstarszeDane = null;
let numerRysowania = 0;

function zAdresu() {
    const p = new URLSearchParams(location.search);
    const wez = (k, dozwolone, domyslna) => (p.get(k) in dozwolone ? p.get(k) : domyslna);
    return {
        widok: wez('widok', WIDOKI, 'przeglad'), okres: wez('okres', OKRESY, 'tydzien'), por: wez('por', POROWNANIA, 'poprzedni'),
        od: p.get('od') || '', do: p.get('do') || '', pod: p.get('pod') || '', pdo: p.get('pdo') || '',
        miara: p.get('miara') || 'wyj', panel: p.get('panel') || '',
        filtry: Object.fromEntries(Object.keys(FILTRY).filter((f) => p.has(f)).map((f) => [f, p.get(f)])),
    };
}

/** Zmienia stan. W `filtry` wartość null usuwa filtr. */
function przejdz({ filtry = {}, ...reszta }) {
    const nowe = { ...stan.filtry, ...filtry };
    // Niższy poziom drill-downu traci sens po zmianie wyższego.
    if ('serwer' in filtry && !('narzedzie' in filtry)) nowe.narzedzie = null;
    if ('serwer' in filtry || 'narzedzie' in filtry) {
        for (const f of ['szczegol', 'wzorzec', 'program', 'rodzaj']) if (!(f in filtry)) nowe[f] = null;
    }
    stan = { ...stan, ...reszta, filtry: Object.fromEntries(Object.entries(nowe).filter(([, v]) => v != null)) };
    const p = new URLSearchParams();
    for (const k of ['widok', 'okres', 'por', 'od', 'do', 'pod', 'pdo', 'miara', 'panel']) if (stan[k]) p.set(k, stan[k]);
    for (const [k, v] of Object.entries(stan.filtry)) p.set(k, v);
    history.pushState(null, '', `?${p}`);
    rysuj();
}

// ---------------------------------------------------------------- przedziały czasu

const przesun = (d, dni, miesiace = 0) => new Date(d.getFullYear(), d.getMonth() + miesiace, d.getDate() + dni, d.getHours(), d.getMinutes());
const zPola = (tekst) => (tekst ? new Date(`${tekst}T00:00`) : null);

/** Okres i okres porównawczy. Niepełny tydzień lub miesiąc porównujemy z tą samą częścią poprzedniego. */
function okresy() {
    const teraz = new Date();
    const dzis = new Date(teraz.getFullYear(), teraz.getMonth(), teraz.getDate());
    const poniedzialek = przesun(dzis, -((dzis.getDay() + 6) % 7));
    const pierwszy = new Date(dzis.getFullYear(), dzis.getMonth(), 1);
    const wczesniej = przesun(pierwszy, 0, -1);
    const tenSamMoment = new Date(Math.min(pierwszy, wczesniej.getTime() + (teraz - pierwszy)));
    const [nowyRok, zeszlyRok] = [new Date(dzis.getFullYear(), 0, 1), new Date(dzis.getFullYear() - 1, 0, 1)];
    let [od, doo, pod, pdo] = {
        dzis: () => [dzis, teraz, przesun(dzis, -1), przesun(teraz, -1)],
        tydzien: () => [poniedzialek, teraz, przesun(poniedzialek, -7), przesun(teraz, -7)],
        '7dni': () => [przesun(dzis, -6), teraz, przesun(dzis, -13), przesun(teraz, -7)],
        'tydzien-1': () => [przesun(poniedzialek, -7), poniedzialek, przesun(poniedzialek, -14), przesun(poniedzialek, -7)],
        miesiac: () => [pierwszy, teraz, wczesniej, tenSamMoment],
        '30dni': () => [przesun(dzis, -29), teraz, przesun(dzis, -59), przesun(teraz, -30)],
        'miesiac-1': () => [wczesniej, pierwszy, przesun(pierwszy, 0, -2), wczesniej],
        rok: () => [nowyRok, teraz, zeszlyRok, przesun(teraz, 0, -12)],
        'rok-1': () => [zeszlyRok, nowyRok, new Date(dzis.getFullYear() - 2, 0, 1), zeszlyRok],
        poczatek: () => [najstarszeDane ?? PELNE_DANE_OD, teraz, null, null],
        wlasny: () => {
            const a = zPola(stan.od) || przesun(dzis, -6);
            const b = przesun(zPola(stan.do) || dzis, 1);
            const dni = Math.round((b - a) / 86_400_000);
            return [a, b, przesun(a, -dni), a];
        },
    }[stan.okres]();
    if (stan.por === 'brak') pod = pdo = null;
    if (stan.por === 'wskazany') {
        pod = zPola(stan.pod);
        pdo = zPola(stan.pdo) && przesun(zPola(stan.pdo), 1);
        if (!pod || !pdo) pod = pdo = null;
    }
    return { od, do: doo, pod, pdo };
}

/** Rok dopisujemy tylko wtedy, gdy nie jest bieżący. */
const dzienTekst = (d) => d.toLocaleDateString('pl-PL', {
    day: 'numeric', month: 'short', year: d.getFullYear() === new Date().getFullYear() ? undefined : 'numeric',
});
const kluczDnia = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;

// ---------------------------------------------------------------- dane

async function api(nazwa, dodatkowe = {}, filtry = stan.filtry) {
    const o = okresy();
    const p = new URLSearchParams({ od: o.od.getTime(), do: o.do.getTime() });
    if (o.pod) {
        p.set('pod', o.pod.getTime());
        p.set('pdo', o.pdo.getTime());
    }
    for (const [k, v] of Object.entries({ ...filtry, ...dodatkowe })) if (v != null) p.set(k, v);
    const odp = await fetch(`/api/${nazwa}?${p}`);
    const dane = await odp.json().catch(() => ({ blad: 'Serwer nie działa. Uruchom ponownie polecenie statystyki.' }));
    if (!odp.ok) throw new Error(dane.blad || `błąd ${odp.status}`);
    return dane;
}

const grupy = (wymiar, filtry) => api('grupy', { wymiar }, filtry);

// ---------------------------------------------------------------- kolumny

const CIAGNIONY = 'Szacowane tokeny wyniku × liczba późniejszych odpowiedzi, które miały go w kontekście (do kompaktacji)';
const K = {
    wyj: { nazwa: 'Tokeny wyjściowe', format: liczba },
    cache_odczyt: { nazwa: 'Odczyt z cache', format: liczba, opis: 'Kontekst ponownie przeczytany z cache przy każdej odpowiedzi' },
    cache_zapis: { nazwa: 'Zapis do cache', format: liczba },
    odpowiedzi: { nazwa: 'Odpowiedzi', format: liczba },
    sesje: { nazwa: 'Sesje', format: liczba },
    czas_modelu: { nazwa: 'Praca modelu', format: czas, opis: 'Od ostatniego zdarzenia przed odpowiedzią do jej końca' },
    wywolania: { nazwa: 'Wywołania', format: liczba },
    bledy: { nazwa: 'Błędy', format: liczba },
    tokeny: { nazwa: 'Tokeny wyników', format: liczba, opis: 'Szacunek z długości tekstu, bez obrazów' },
    ciagniony: { nazwa: 'Koszt ciągniony', format: liczba, opis: CIAGNIONY },
    obrazy: { nazwa: 'Obrazy', format: liczba },
    mediana: { nazwa: 'Mediana czasu', format: czas },
    p95: { nazwa: '95% poniżej', format: czas, opis: '95% wywołań trwało krócej' },
    czas_narzedzi: { nazwa: 'Praca narzędzi', format: czas, opis: 'Suma czasów wywołań, bez czekania na człowieka i bez wywołań dłuższych niż godzina (zwykle zamknięta sesja); równoległe liczą się osobno' },
    czeka: { nazwa: 'Czekanie', format: czas, opis: 'Czekanie na człowieka: pytania, zgody udzielane ręcznie i narzędzia czekające na wiadomość' },
    ostatnio: { nazwa: 'Ostatnio', format: data },
    uzycia: { nazwa: 'Użycia', format: liczba, opis: 'Jedno polecenie może uruchomić ten sam program kilka razy' },
    ciagniony_maks: { nazwa: 'Koszt najwyżej', format: liczba, opis: 'Koszt ciągniony całych wyników poleceń, w których to wystąpiło, także razem z innymi krokami' },
};
const kol = (...klucze) => klucze.map((k) => ({ klucz: k, ...K[k] }));

// ---------------------------------------------------------------- widoki

const karta = (tytul, opis, ...tresc) => el('section', { class: 'karta' }, el('h2', {}, tytul), opis && el('p', { class: 'opis' }, opis), ...tresc);

function kafle(d) {
    const pola = ['wyj', 'cache_odczyt', 'odpowiedzi', 'sesje', 'czas_modelu', 'wywolania', 'bledy', 'czas_narzedzi', 'czeka'];
    return el('div', { class: 'kafle' }, pola.map((k) => el('div', { class: 'kafel', title: K[k].opis },
        el('div', { class: 'etykieta' }, K[k].nazwa),
        el('div', { class: 'wartosc' }, K[k].format(d.teraz[k])),
        d.przed && el('div', { class: 'zmiana' }, zmiana(d.teraz[k], d.przed[k]), d.przed[k] ? ` z ${K[k].format(d.przed[k])}` : ''))));
}

function wykresDni(dni) {
    const miary = ['wyj', 'odpowiedzi', 'czas_modelu', 'wywolania', 'tokeny', 'ciagniony', 'czas_narzedzi', 'bledy'];
    const miara = miary.includes(stan.miara) ? stan.miara : 'wyj';
    const wartosci = Object.fromEntries(dni.map((d) => [d.klucz, d[miara] || 0]));
    const o = okresy();
    const pierwszy = Object.keys(wartosci).sort()[0];
    const start = new Date(Math.max(new Date(o.od.getFullYear(), o.od.getMonth(), o.od.getDate()), pierwszy ? zPola(pierwszy) : 0));
    let punkty = [];
    for (let d = start; d < o.do; d = przesun(d, 1)) {
        punkty.push({ dzien: d, etykieta: dzienTekst(d), opis: d.toLocaleDateString('pl-PL', { dateStyle: 'full' }), wartosc: wartosci[kluczDnia(d)] || 0 });
    }
    const tygodniami = punkty.length > 100;
    if (tygodniami) {
        const tygodnie = new Map();
        for (const p of punkty) {
            const pon = przesun(p.dzien, -((p.dzien.getDay() + 6) % 7));
            const t = tygodnie.get(+pon) || { etykieta: dzienTekst(pon), opis: `Tydzień od ${dzienTekst(pon)}`, wartosc: 0 };
            t.wartosc += p.wartosc;
            tygodnie.set(+pon, t);
        }
        punkty = [...tygodnie.values()];
    }
    const wybor = el('select', { 'aria-label': 'Miara', onchange: (e) => przejdz({ miara: e.target.value }) },
        miary.map((m) => el('option', { value: m, selected: m === miara }, K[m].nazwa)));
    return el('section', { class: 'karta' },
        el('div', { class: 'naglowek' }, el('h2', {}, `${K[miara].nazwa} ${tygodniami ? 'w tygodniach' : 'w dniach'}`), wybor),
        slupki(punkty, K[miara].format, `${K[miara].nazwa} w czasie`),
        el('details', {}, el('summary', {}, 'Dane w tabeli'),
            tabela(punkty.map((p) => ({ nazwa: p.opis, [miara]: p.wartosc })), kol(miara), { nazwa: 'Okres', limit: 31 })));
}

async function przeglad() {
    const [suma, dni, repo, modele, serwery] = await Promise.all([
        api('podsumowanie'), grupy('dzien'), grupy('repo'), grupy('model'), grupy('serwer')]);
    return [
        kafle(suma),
        wykresDni(dni),
        el('div', { class: 'obok' },
            karta('Repozytoria', 'Tokeny wyjściowe', ranking(repo, 'wyj', liczba, (w) => przejdz({ filtry: { repo: w.klucz } }))),
            karta('Modele', 'Tokeny wyjściowe', ranking(modele, 'wyj', liczba, (w) => przejdz({ widok: 'modele', filtry: { model: w.klucz } }))),
            karta('Narzędzia i serwery MCP', 'Koszt ciągniony wyników, szacunek w tokenach', ranking(serwery, 'ciagniony', liczba,
                (w) => przejdz({ widok: 'narzedzia', filtry: { serwer: w.klucz } })))),
    ];
}

async function modele() {
    const [m, e] = await Promise.all([grupy('model'), grupy('effort')]);
    const kolumny = kol('wyj', 'odpowiedzi', 'sesje', 'cache_odczyt', 'cache_zapis', 'czas_modelu', 'wywolania');
    return [
        karta('Modele', 'Kliknij model, żeby zobaczyć, z jaką siłą działał.',
            tabela(m, kolumny, { glowna: 'wyj', nazwa: 'Model', klik: (w) => przejdz({ filtry: { model: w.klucz } }) })),
        karta(stan.filtry.model ? `Siła działania: ${stan.filtry.model}` : 'Siła działania', null,
            tabela(e, kolumny, { glowna: 'wyj', nazwa: 'Siła', klik: (w) => przejdz({ filtry: { effort: w.klucz } }) })),
    ];
}

const nazwaSerwera = (klucz) => listy.serwer?.find((s) => s.klucz === klucz)?.nazwa ?? klucz;

function okruszki() {
    const f = stan.filtry;
    const czesci = [];
    const dodaj = (tekst, filtry) => czesci.push(el('button', { type: 'button', onclick: () => przejdz({ filtry }) }, tekst), '›');
    if (f.serwer != null || f.narzedzie) dodaj('Wszystkie serwery', { serwer: null, narzedzie: null });
    if (f.narzedzie && f.serwer != null) dodaj(nazwaSerwera(f.serwer), { narzedzie: null });
    const glebiej = f.program || f.rodzaj || f.szczegol;
    if (f.narzedzie && glebiej) dodaj(f.narzedzie, { szczegol: null, wzorzec: null, program: null, rodzaj: null });
    if (f.program && f.rodzaj) dodaj(f.rodzaj, { program: null, wzorzec: null });
    czesci.push(el('strong', {}, glebiej || f.narzedzie || (f.serwer != null ? nazwaSerwera(f.serwer) : 'Narzędzia wbudowane i serwery MCP')));
    return el('div', { class: 'okruszki' }, czesci);
}

async function narzedzia() {
    const f = stan.filtry;
    if (f.narzedzie) return narzedzie();
    const kolumny = kol('ciagniony', 'wywolania', 'tokeny', 'obrazy', 'bledy', 'mediana', 'p95', 'czas_narzedzi', 'czeka');
    const wymiar = f.serwer != null ? 'narzedzie' : 'serwer';
    const wiersze = await grupy(wymiar);
    return [el('section', { class: 'karta' }, okruszki(), tabela(wiersze, kolumny, {
        glowna: 'ciagniony', nazwa: wymiar === 'serwer' ? 'Serwer' : 'Narzędzie', limit: 25,
        klik: (w) => przejdz({ filtry: wymiar === 'serwer' ? { serwer: w.klucz } : { serwer: w.serwer, narzedzie: w.klucz } }),
    }))];
}

// Narzędzia uruchamiające polecenia powłoki; serwer rozkłada je na kroki.
const Z_POLECENIEM = ['Bash', 'Monitor', 'execute_terminal_command', 'run_in_terminal'];

async function kroki(wymiar, calosc) {
    const wiersze = await api('kroki', { wymiar });
    const pewne = wiersze.reduce((a, w) => a + (w.ciagniony || 0), 0);
    const udzial = calosc ? Math.round(pewne / calosc * 100) : 0;
    const doCzego = wymiar === 'program' ? 'jednego programu' : 'jednego rodzaju pracy';
    const kolumny = kol('wywolania', 'uzycia', 'ciagniony', 'ciagniony_maks', 'bledy', 'sesje_w', 'ostatnio').map((k) => ({
        ...k,
        ...(k.klucz === 'sesje_w' && K.sesje),
        ...(k.klucz === 'ciagniony' && { nazwa: 'Koszt pewny', opis: `Koszt ciągniony wyników, które na pewno pochodzą z ${doCzego}` }),
    }));
    return [
        el('p', { class: 'opis' }, `Polecenie ma jeden wspólny wynik. Do ${doCzego} da się przypisać ${udzial}% kosztu ciągnionego, `
            + 'a reszta to wyniki kilku kroków naraz. Wywołanie liczy się w każdym wierszu, którego dotyczy, więc wierszy nie należy sumować. '
            + 'Drobiazgi takie jak cd i echo są pominięte.'),
        tabela(wiersze, wymiar === 'program' ? kolumny : kolumny.filter((k) => k.klucz !== 'uzycia'), {
            glowna: 'wywolania', nazwa: FILTRY[wymiar], limit: 25,
            klik: (w) => przejdz({ panel: wymiar === 'program' ? 'najwieksze' : 'programy', filtry: { [wymiar]: w.klucz } }),
        }),
    ];
}

/** Najniższy poziom: jedno narzędzie. Szczegóły pobieramy dopiero po wybraniu panelu. */
async function narzedzie() {
    const PANELE = {
        najwieksze: 'Największe wyniki', ciagniete: 'Najdłużej ciągnięte', bledy: 'Najczęstsze błędy', najdluzsze: 'Najdłużej trwające',
        programy: 'Programy', rodzaje: 'Rodzaj pracy', podzial: 'Czego dotyczyły', sesje: 'Sesje',
    };
    const maPodzial = ['Read', 'Edit', 'Write', 'Skill', 'Agent'].includes(stan.filtry.narzedzie);
    if (!maPodzial) delete PANELE.podzial;
    if (!Z_POLECENIEM.includes(stan.filtry.narzedzie)) {
        delete PANELE.programy;
        delete PANELE.rodzaje;
    }
    const panel = stan.panel in PANELE ? stan.panel : 'najwieksze';
    const suma = await api('podsumowanie');
    const pola = ['wywolania', 'bledy', 'tokeny', 'ciagniony', 'obrazy', 'czas_narzedzi', 'czeka'];
    const przyciski = el('div', { class: 'wybor' }, Object.entries(PANELE).map(([k, n]) => el('button', {
        type: 'button', 'aria-pressed': String(k === panel), onclick: () => przejdz({ panel: k, filtry: { wzorzec: null } }),
    }, n)));
    let tresc;
    if (panel === 'bledy' && !stan.filtry.wzorzec) {
        const w = await api('grupy', { wymiar: 'wzorzec', blad: 1 });
        const opis = Z_POLECENIEM.includes(stan.filtry.narzedzie) && el('p', { class: 'opis' },
            'Po kodzie wyjścia stoi program, który go zwrócił. „(niejasne)” znaczy, że mógł to być jeden z kilku, a „(nie uruchomiono)”, że Claude Code odmówił wykonania polecenia.');
        tresc = tabela(w, kol('bledy', 'sesje_w', 'ostatnio').map((k) => (k.klucz === 'sesje_w' ? { ...k, ...K.sesje } : k)),
            { glowna: 'bledy', nazwa: 'Wzorzec błędu', limit: 25, klik: (x) => przejdz({ filtry: { wzorzec: x.klucz } }) });
        if (opis) tresc = [opis, tresc];
    } else if (panel === 'programy' || panel === 'rodzaje') {
        tresc = await kroki(panel === 'programy' ? 'program' : 'rodzaj', suma.teraz.ciagniony);
    } else if (panel === 'podzial') {
        tresc = tabela(await grupy('szczegol'), kol('ciagniony', 'wywolania', 'tokeny', 'bledy', 'mediana', 'p95'), {
            glowna: 'ciagniony', nazwa: 'Dotyczy', limit: 25, klik: (x) => przejdz({ panel: 'najwieksze', filtry: { szczegol: x.klucz } }) });
    } else if (panel === 'sesje') {
        tresc = tabela(await grupy('sesja'), kol('ciagniony', 'wywolania', 'tokeny', 'bledy', 'ostatnio'), {
            glowna: 'ciagniony', nazwa: 'Sesja', klik: otworzSesje });
    } else {
        const sort = { najwieksze: 'tokeny', ciagniete: 'ciagniony', najdluzsze: 'czas_ms', bledy: 'ts' }[panel];
        tresc = listaWywolan(await api('wywolania', { sort, limit: 100, blad: panel === 'bledy' ? 1 : null }), sort);
    }
    return [el('section', { class: 'karta' }, okruszki(),
        el('div', { class: 'kafle' }, pola.map((k) => el('div', { class: 'kafel', title: K[k].opis },
            el('div', { class: 'etykieta' }, K[k].nazwa), el('div', { class: 'wartosc' }, K[k].format(suma.teraz[k])),
            suma.przed && el('div', { class: 'zmiana' }, zmiana(suma.teraz[k], suma.przed[k]))))),
        przyciski,
        stan.filtry.wzorzec && el('p', { class: 'opis' }, `Błędy według wzorca: ${stan.filtry.wzorzec}`),
        ...[tresc].flat())];
}

function listaWywolan(wiersze, sort) {
    const kolumny = [
        { klucz: 'ts', nazwa: 'Kiedy', format: data },
        { klucz: 'tokeny', ...K.tokeny },
        { klucz: 'krotnosc', nazwa: 'Krotność', format: liczba, opis: 'Ile późniejszych odpowiedzi miało ten wynik w kontekście' },
        { klucz: 'ciagniony', ...K.ciagniony },
        { klucz: 'obrazy', ...K.obrazy },
        { klucz: 'czas_ms', nazwa: 'Czas', format: czas },
        { klucz: 'repo', nazwa: 'Repozytorium', tekst: true },
    ];
    const opisane = wiersze.map((w) => ({ ...w, nazwa: w.tytul }));
    return tabela(opisane, kolumny, {
        glowna: sort, nazwa: 'Wywołanie w sesji', limit: 20, klik: pokazWywolanie,
        pod: (w) => [w.szczegol, w.wzorzec, w.model].filter(Boolean).join(' · '),
    });
}

async function pokazWywolanie(w) {
    const okno = $('wywolanie');
    const pole = (nazwa, wartosc) => el('div', {}, el('dt', {}, nazwa), el('dd', {}, wartosc));
    const tresc = el('div', {}, el('p', { class: 'pusto' }, 'Czytam transkrypt…'));
    okno.replaceChildren(
        el('div', { class: 'naglowek' }, el('h2', {}, `${w.nazwa_serwera} › ${w.narzedzie}`),
            el('button', { type: 'button', onclick: () => okno.close() }, 'Zamknij')),
        el('dl', {}, pole('Sesja', el('button', { class: 'wejdz', type: 'button', onclick: () => { okno.close(); otworzSesje({ klucz: w.sesja, nazwa: w.tytul }); } }, w.tytul)),
            pole('Repozytorium', w.repo), pole('Kiedy', data(w.ts)), pole('Model', `${w.model}, ${w.effort}`),
            pole('Wynik', `${liczba(w.zn_wy)} znaków, ok. ${liczba(w.tokeny)} tokenów`),
            pole('Koszt ciągniony', `${liczba(w.ciagniony)} (× ${liczba(w.krotnosc)})`),
            pole('Czas', w.czeka_ms ? `${czas(w.czeka_ms)}, z czekaniem na człowieka` : czas(w.czas_ms))),
        tresc);
    okno.showModal();
    try {
        const t = await (await fetch(`/api/wywolania/${encodeURIComponent(w.id)}`)).json();
        if (!t.dostepna) {
            tresc.replaceChildren(el('p', { class: 'pusto' }, 'Transkryptu tej sesji już nie ma. Zostały tylko liczby.'));
            return;
        }
        tresc.replaceChildren(el('h3', {}, 'Wejście'), el('pre', {}, t.wejscie),
            el('h3', {}, t.obrazy ? `Wynik (oraz obrazy: ${t.obrazy})` : 'Wynik'), el('pre', {}, t.wynik || '(bez tekstu)'));
    } catch {
        tresc.replaceChildren(el('p', { class: 'blad' }, 'Nie udało się odczytać transkryptu.'));
    }
}

function otworzSesje(w) {
    przejdz({ widok: 'sesje', filtry: { sesja: w.klucz, serwer: null, narzedzie: null } });
}

async function sesje() {
    const f = stan.filtry;
    const kolumny = kol('wyj', 'odpowiedzi', 'cache_odczyt', 'czas_modelu', 'wywolania', 'ciagniony', 'czas_narzedzi', 'czeka', 'ostatnio');
    if (f.sesja) {
        const [suma, narz, mod] = await Promise.all([api('podsumowanie'), grupy('narzedzie'), grupy('model')]);
        return [
            el('div', { class: 'okruszki' }, el('button', { type: 'button', onclick: () => przejdz({ filtry: { sesja: null } }) }, 'Wszystkie sesje'), '›',
                el('strong', {}, etykietySesji[f.sesja] || f.sesja.slice(0, 8))),
            kafle(suma),
            karta('Narzędzia w tej sesji', null, tabela(narz, kol('ciagniony', 'wywolania', 'tokeny', 'bledy', 'czas_narzedzi', 'czeka'), {
                glowna: 'ciagniony', nazwa: 'Narzędzie', pod: (w) => w.nazwa_serwera,
                klik: (w) => przejdz({ widok: 'narzedzia', filtry: { serwer: w.serwer, narzedzie: w.klucz } }) })),
            karta('Modele w tej sesji', null, tabela(mod, kol('wyj', 'odpowiedzi', 'cache_odczyt', 'czas_modelu'), { glowna: 'wyj', nazwa: 'Model' })),
        ];
    }
    const [repo, ses] = await Promise.all([grupy('repo'), grupy('sesja')]);
    const biezace = ses.filter((s) => s.odpowiedzi || s.wywolania).map(({ przed, ...s }) => s);
    return [
        !f.repo && karta('Repozytoria', null, tabela(repo, [...kol('wyj', 'odpowiedzi', 'sesje'), ...kolumny.slice(2)], {
            glowna: 'wyj', nazwa: 'Repozytorium', klik: (w) => przejdz({ filtry: { repo: w.klucz } }) })),
        karta(f.repo ? `Sesje: ${f.repo}` : 'Sesje', null, tabela(biezace, kolumny, { glowna: 'wyj', nazwa: 'Sesja', limit: 25, klik: otworzSesje })),
    ].filter(Boolean);
}

async function skille() {
    const wiersze = await api('skille');
    const serwery = await grupy('serwer');
    const pluginy = new Map();
    const dolicz = (nazwa, pola) => {
        const p = pluginy.get(nazwa) || { klucz: nazwa, nazwa, uruchomienia: 0, wyj: 0, wywolania: 0 };
        for (const [k, v] of Object.entries(pola)) p[k] += v || 0;
        pluginy.set(nazwa, p);
    };
    for (const s of wiersze) if (s.plugin) dolicz(s.plugin, { uruchomienia: s.uruchomienia, wyj: s.wyj });
    for (const s of serwery) if (s.klucz.startsWith('plugin_')) dolicz(s.klucz.slice(7).split('_')[0], { wywolania: s.wywolania });
    return [
        karta('Skille', 'Uruchomienia przez Claude i poleceniem. Tokeny to odpowiedzi, które Claude Code przypisał do skilla.',
            tabela(wiersze, [{ klucz: 'uruchomienia', nazwa: 'Uruchomienia', format: liczba }, ...kol('wyj', 'odpowiedzi', 'cache_odczyt')],
                { glowna: 'wyj', nazwa: 'Skill', klik: (w) => przejdz({ widok: 'przeglad', filtry: { skill: w.klucz } }) })),
        karta('Pluginy', 'Suma po skillach i serwerach MCP z pluginów. Skille bez przedrostka pluginu tu nie wchodzą.',
            tabela([...pluginy.values()], [{ klucz: 'uruchomienia', nazwa: 'Uruchomienia skilli', format: liczba }, ...kol('wyj'),
                { klucz: 'wywolania', nazwa: 'Wywołania MCP', format: liczba }], { nazwa: 'Plugin' })),
    ];
}

/** Pokazuje, jak wyłączyć serwery MCP. Ustawień Claude dashboard sam nie zmienia. */
function pokazWylaczanie(serwery) {
    const okno = $('wywolanie');
    const reguly = JSON.stringify({ permissions: { deny: serwery.map((s) => `mcp__${s.klucz}`) } }, null, 4);
    const kopiuj = el('button', { type: 'button', onclick: async () => {
        try {
            await navigator.clipboard.writeText(reguly);
            kopiuj.textContent = 'Skopiowane';
        } catch {
            getSelection().selectAllChildren(tresc);
            kopiuj.textContent = 'Zaznaczone, skopiuj z klawiatury';
        }
    } }, 'Kopiuj');
    const tresc = el('pre', {}, reguly);
    const jeden = serwery.length === 1 && serwery[0];
    const inaczej = jeden && (
        jeden.klucz === 'Claude_Code_iOS_Simulator' ? 'Prościej: w ustawieniach aplikacji, na stronie Code (w niektórych wersjach Claude Code), wyłącz „iOS Simulator”.'
            : jeden.klucz.startsWith('plugin_') ? `Serwer należy do pluginu „${jeden.klucz.slice(7).split('_')[0]}”. Jeśli nie używasz całego pluginu, możesz wyłączyć go w ustawieniach pluginów.`
                : /^[0-9a-f-]{36}$/.test(jeden.klucz) ? 'To konektor z Twojego konta. Możesz też wyłączyć go w menu „+” przy polu wiadomości albo odłączyć w ustawieniach konektorów.'
                    : 'Jeśli ten serwer był dodany ręcznie, można go też usunąć z konfiguracji. Wbudowany w aplikację wyłączysz regułą.');
    okno.replaceChildren(
        el('div', { class: 'naglowek' }, el('h2', {}, jeden ? `Jak wyłączyć ${jeden.nazwa}` : `Jak wyłączyć nieużywane serwery (${serwery.length})`),
            el('button', { type: 'button', onclick: () => okno.close() }, 'Zamknij')),
        ...[
            inaczej && el('p', {}, inaczej),
            el('p', {}, 'Reguła w pliku ~/.claude/settings.json usuwa narzędzia serwera z kontekstu od następnej sesji. Jeśli plik ma już sekcję permissions.deny, dopisz do niej same nazwy. Usunięcie wpisu przywraca serwer.'),
            !jeden && el('p', {}, 'Usuń z listy serwery, z których chcesz jeszcze korzystać. Nazwy ccd_… to funkcje samej aplikacji, na przykład okna i pasek boczny.'),
            tresc, el('p', {}, kopiuj),
        ].filter(Boolean));
    okno.showModal();
}

async function dostepnosc() {
    const wiersze = await api('mcp');
    const kolumny = [
        { klucz: 'stan', nazwa: 'Stan', tekst: true },
        { klucz: 'def_ciagniony', nazwa: 'Koszt definicji', format: liczba, opis: 'Rozmiar wczytanych definicji narzędzi × odpowiedzi w sesjach z tym serwerem; dane od października' },
        { klucz: 'definicje', nazwa: 'Definicje, tokeny', format: liczba, opis: 'Łączny rozmiar definicji narzędzi, które trafiły do kontekstu' },
        { klucz: 'sesje', nazwa: 'Sesje z dostępem', format: liczba },
        { klucz: 'sesje_uzyte', nazwa: 'Sesje z użyciem', format: liczba },
        { klucz: 'narzedzia', nazwa: 'Narzędzia', format: liczba },
        { klucz: 'narzedzia_uzyte', nazwa: 'Użyte', format: liczba },
        { klucz: 'wywolania', nazwa: 'Wywołania', format: liczba },
        { klucz: 'ostatnio', nazwa: 'Ostatnie użycie', format: data, opis: 'Kiedykolwiek, także poza wybranym okresem' },
    ];
    const wylacz = { klucz: 'wylacz', nazwa: '', wartosc: () => 0, pokaz: (w) => el('button', { type: 'button', onclick: () => pokazWylaczanie([w]) }, 'Jak wyłączyć') };
    const bezZer = kolumny.filter((k) => !['stan', 'sesje_uzyte', 'narzedzia_uzyte', 'wywolania'].includes(k.klucz));
    const czesc = (tytul, opis, lista, wybrane = kolumny) => karta(`${tytul} (${lista.length})`, opis, tabela(lista, wybrane, {
        glowna: 'def_ciagniony', nazwa: 'Serwer', klik: (w) => przejdz({ widok: 'narzedzia', filtry: { serwer: w.klucz } }) }));
    const wg = (...stany) => wiersze.filter((w) => stany.includes(w.stan));
    const nieuzywane = wg('nieużywany').sort((a, b) => b.def_ciagniony - a.def_ciagniony);
    return [
        czesc('Podłączone, ale nieużywane', 'Kandydaci do wyłączenia. Najwięcej zyskasz na serwerach z dużym kosztem definicji; narzędzia ładowane na żądanie zajmują w kontekście głównie nazwę.', nieuzywane, [...bezZer, wylacz]),
        nieuzywane.length > 1 && el('div', {}, el('button', { type: 'button', onclick: () => pokazWylaczanie(nieuzywane) }, 'Jak wyłączyć wszystkie nieużywane')),
        czesc('Bez działającego połączenia', 'Wymagały logowania albo nie wystartowały.', wg('wymaga logowania', 'nie wystartował')),
        czesc('Używane', null, wg('używany')),
    ].filter(Boolean);
}

const RYSUJ = { przeglad, narzedzia, modele, sesje, skille, dostepnosc };

// ---------------------------------------------------------------- rama strony

function rysujFiltry() {
    const wybor = (nazwa, opcje, wartosc, zmien, aktywny) => el('label', { class: aktywny && 'aktywny' }, nazwa,
        el('select', { onchange: (e) => zmien(e.target.value) }, opcje.map(([k, n]) => el('option', { value: k, selected: k === wartosc }, n))));
    const dataPole = (nazwa, klucz) => el('label', {}, nazwa, el('input', { type: 'date', value: stan[klucz], onchange: (e) => przejdz({ [klucz]: e.target.value }) }));
    const elementy = [wybor('Okres', Object.entries(OKRESY), stan.okres, (v) => przejdz({ okres: v }))];
    if (stan.okres === 'wlasny') elementy.push(dataPole('Od', 'od'), dataPole('Do (włącznie)', 'do'));
    elementy.push(wybor('Porównaj z', Object.entries(POROWNANIA), stan.por, (v) => przejdz({ por: v })));
    if (stan.por === 'wskazany') elementy.push(dataPole('Porównaj od', 'pod'), dataPole('Porównaj do', 'pdo'));
    for (const f of W_LISTACH) {
        let opcje = listy[f] || [];
        if (f === 'narzedzie' && stan.filtry.serwer != null) opcje = opcje.filter((n) => n.serwer === stan.filtry.serwer);
        // „*” oznacza brak filtra, bo pusta wartość to narzędzia wbudowane.
        elementy.push(wybor(FILTRY[f], [['*', 'Wszystkie'], ...opcje.map((o) => [o.klucz, o.nazwa])], stan.filtry[f] ?? '*',
            (v) => przejdz({ filtry: { [f]: v === '*' ? null : v } }), f in stan.filtry));
    }
    const nazwy = { serwer: nazwaSerwera, sesja: (s) => etykietySesji[s] || s.slice(0, 8) };
    elementy.push(el('div', { class: 'znaczniki' }, Object.entries(stan.filtry).map(([f, v]) => el('button', {
        class: 'znacznik', type: 'button', title: 'Usuń filtr', onclick: () => przejdz({ filtry: { [f]: null } }),
    }, `${FILTRY[f]}: ${nazwy[f]?.(v) ?? v} ×`))));
    $('filtry').replaceChildren(...elementy);
}

function rysujZakladki() {
    $('zakladki').replaceChildren(...Object.entries(WIDOKI).map(([k, n]) => el('button', {
        type: 'button', 'aria-current': k === stan.widok && 'page', onclick: () => przejdz({ widok: k }),
    }, n)));
}

function rysujStopke(s) {
    const o = okresy();
    const zakres = (a, b) => `${dzienTekst(a)} – ${dzienTekst(new Date(b - 1))}`;
    const nieznane = s.nierozpoznane.reduce((a, n) => a + n.ile, 0);
    $('skan').textContent = s.skan ? `Dane z ${data(s.skan.kiedy)}` : '';
    $('stopka').replaceChildren(...[
        `Okres: ${zakres(o.od, o.do)}${o.pod ? `, porównanie: ${zakres(o.pod, o.pdo)}` : ''}.`,
        o.od < PELNE_DANE_OD && 'Dane sprzed sierpnia 2026 są niepełne, bo część transkryptów została skasowana.',
        `Tokeny wyników narzędzi to szacunek: ${String(s.znaki_na_token).replace('.', ',')} znaku na token, bez obrazów.`,
        s.bez_transkryptu > 0 && `Transkrypty, których już nie ma na dysku: ${s.bez_transkryptu}. Ich liczby zostały w bazie.`,
        nieznane > 0 && `Nierozpoznane rekordy: ${nieznane} (${s.nierozpoznane.map((n) => `${n.nazwa}: ${n.ile}`).join(', ')}).`,
    ].filter(Boolean).map((t) => el('div', {}, t)));
}

async function rysuj() {
    const numer = ++numerRysowania;
    rysujFiltry();
    rysujZakladki();
    $('tresc').classList.add('laduje');
    try {
        const [widok, s] = await Promise.all([RYSUJ[stan.widok](), api('stan')]);
        if (numer !== numerRysowania) return;
        $('tresc').replaceChildren(...widok);
        rysujStopke(s);
    } catch (e) {
        if (numer !== numerRysowania) return;
        $('tresc').replaceChildren(el('p', { class: 'blad' }, `Nie udało się pobrać danych: ${e.message}`));
    } finally {
        if (numer === numerRysowania) $('tresc').classList.remove('laduje');
    }
}

async function wczytajListy() {
    const p = new URLSearchParams({ wymiar: 'sesja' });
    const [f, s, zakres] = await Promise.all([fetch('/api/filtry'), fetch(`/api/grupy?${p}`), fetch('/api/stan')]);
    listy = await f.json();
    const { od } = await zakres.json();
    najstarszeDane = od && new Date(od);
    etykietySesji = Object.fromEntries((await s.json()).map((w) => [w.klucz, w.nazwa]));
}

$('odswiez').addEventListener('click', async (e) => {
    const przycisk = e.currentTarget;
    przycisk.disabled = true;
    przycisk.textContent = 'Odświeżam…';
    try {
        const odp = await fetch('/api/odswiez', { method: 'POST' });
        if (!odp.ok) throw new Error((await odp.json()).blad);
        await wczytajListy();
        await rysuj();
    } catch (blad) {
        $('skan').textContent = `Odświeżenie nie powiodło się: ${blad.message}`;
    } finally {
        przycisk.disabled = false;
        przycisk.textContent = 'Odśwież dane';
    }
});
$('wywolanie').addEventListener('click', (e) => { if (e.target === e.currentTarget) e.currentTarget.close(); });
addEventListener('popstate', () => { stan = zAdresu(); rysuj(); });

await wczytajListy().catch(() => {});
rysuj();
