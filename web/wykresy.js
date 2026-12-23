// Elementy rysowania. Nazwy pochodzą z danych, więc trafiają do strony tylko jako tekst, nigdy jako HTML.

export function el(znacznik, atrybuty = {}, ...dzieci) {
    const e = document.createElement(znacznik);
    for (const [k, v] of Object.entries(atrybuty)) {
        if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
        else if (k === 'style') Object.assign(e.style, v);
        else if (v === true) e.setAttribute(k, '');
        else if (v !== false && v != null) e.setAttribute(k, v);
    }
    e.append(...dzieci.flat().filter((d) => d != null && d !== false));
    return e;
}

function svg(znacznik, atrybuty = {}, ...dzieci) {
    const e = document.createElementNS('http://www.w3.org/2000/svg', znacznik);
    for (const [k, v] of Object.entries(atrybuty)) e.setAttribute(k, v);
    e.append(...dzieci);
    return e;
}

const LICZBA = new Intl.NumberFormat('pl-PL', { maximumFractionDigits: 0 });
const SKROT = new Intl.NumberFormat('pl-PL', { maximumFractionDigits: 1 });

export function liczba(n) {
    if (n == null) return '–';
    const a = Math.abs(n);
    if (a >= 1e9) return `${SKROT.format(n / 1e9)} mld`;
    if (a >= 1e6) return `${SKROT.format(n / 1e6)} mln`;
    if (a >= 1e4) return `${SKROT.format(n / 1e3)} tys.`;
    return LICZBA.format(n);
}

export function czas(ms) {
    if (ms == null) return '–';
    if (ms < 1000) return `${LICZBA.format(ms)} ms`;
    if (ms < 60_000) return `${SKROT.format(ms / 1000)} s`;
    if (ms < 3_600_000) return `${SKROT.format(ms / 60_000)} min`;
    return `${SKROT.format(ms / 3_600_000)} godz.`;
}

export function data(ts) {
    return ts == null ? '–' : new Date(ts).toLocaleString('pl-PL', { dateStyle: 'short', timeStyle: 'short' });
}

/** Zmiana względem poprzedniego okresu. Bez kolorów, bo większe zużycie nie jest samo w sobie dobre ani złe. */
export function zmiana(teraz, przed) {
    teraz ||= 0;
    przed ||= 0;
    if (!przed) return teraz ? 'nowe' : '–';
    const p = (teraz - przed) / przed * 100;
    if (Math.abs(p) < 0.5) return 'bez zmian';
    if (p > 999) return `▲ ${SKROT.format(teraz / przed)}×`;
    return `${p > 0 ? '▲' : '▼'} ${LICZBA.format(Math.abs(p))}%`;
}

function pokazPodpowiedz(zdarzenie, wartosc, opisy) {
    const p = document.getElementById('podpowiedz');
    p.replaceChildren(el('strong', {}, wartosc), ...opisy.map((o) => el('div', {}, el('span', {}, o))));
    p.hidden = false;
    const r = zdarzenie.currentTarget.getBoundingClientRect();
    const x = zdarzenie.clientX || r.left + r.width / 2;
    const y = zdarzenie.clientY || r.top;
    p.style.left = `${Math.max(8, Math.min(x + 12, innerWidth - p.offsetWidth - 8))}px`;
    p.style.top = `${Math.max(8, y - p.offsetHeight - 12)}px`;
}

function ukryjPodpowiedz() {
    document.getElementById('podpowiedz').hidden = true;
}

/** Kreski osi. Czas dzielimy w godzinach, minutach albo sekundach, żeby podziałka była okrągła. */
function skala(maks, format) {
    const jednostka = format === czas ? [3_600_000, 60_000, 1000].find((j) => maks >= j) ?? 1 : 1;
    const rzad = 10 ** Math.floor(Math.log10(maks / jednostka / 3));
    const krok = jednostka * [1, 2, 2.5, 5, 10].map((m) => m * rzad).find((k) => maks / jednostka / k <= 4);
    const kreski = [];
    for (let v = 0; v < maks + krok; v += krok) kreski.push(v);
    return kreski;
}

/** Słupki w czasie. `punkty`: [{etykieta, opis, wartosc}], `format`: liczba albo czas. */
export function slupki(punkty, format, opisWykresu) {
    const ramka = el('div', { style: { minHeight: '220px' } });
    const rysuj = () => {
        const szer = ramka.clientWidth;
        if (!szer) return;
        const [wys, lewy, dol, gora] = [220, 74, 24, 10];
        const maks = Math.max(...punkty.map((p) => p.wartosc), 0);
        const obraz = svg('svg', { width: szer, height: wys, role: 'group', 'aria-label': opisWykresu });
        if (!maks) {
            ramka.replaceChildren(el('p', { class: 'pusto' }, 'Brak danych w tym okresie.'));
            return;
        }
        const kreski = skala(maks, format);
        const szczyt = kreski[kreski.length - 1];
        const y = (v) => gora + (wys - dol - gora) * (1 - v / szczyt);
        for (const k of kreski) {
            obraz.append(
                svg('line', { class: k ? 'siatka' : 'os', x1: lewy, x2: szer, y1: y(k), y2: y(k) }),
                svg('text', { x: lewy - 8, y: y(k) + 4, 'text-anchor': 'end' }, k ? format(k) : '0'));
        }
        const pas = (szer - lewy) / punkty.length;
        const grubosc = Math.min(24, Math.max(1, pas - 2));
        const coIle = Math.ceil(54 / pas);
        punkty.forEach((p, i) => {
            const srodek = lewy + pas * (i + 0.5);
            const g = svg('g', { tabindex: 0, role: 'img', 'aria-label': `${p.opis}: ${format(p.wartosc)}` });
            const h = y(0) - y(p.wartosc);
            const r = Math.min(4, grubosc / 2, h);
            const [x0, x1, y0, y1] = [srodek - grubosc / 2, srodek + grubosc / 2, y(0), y(0) - h];
            g.append(
                svg('rect', { x: srodek - pas / 2, y: gora, width: pas, height: wys - dol - gora, fill: 'transparent' }),
                svg('path', { class: 'slupek', d: `M${x0},${y0}V${y1 + r}Q${x0},${y1} ${x0 + r},${y1}H${x1 - r}Q${x1},${y1} ${x1},${y1 + r}V${y0}Z` }));
            for (const z of ['pointermove', 'focus']) g.addEventListener(z, (e) => pokazPodpowiedz(e, format(p.wartosc), [p.opis]));
            for (const z of ['pointerleave', 'blur']) g.addEventListener(z, ukryjPodpowiedz);
            obraz.append(g);
            if (i % coIle === 0) obraz.append(svg('text', { x: srodek, y: wys - 6, 'text-anchor': 'middle' }, p.etykieta));
        });
        ramka.replaceChildren(obraz);
    };
    new ResizeObserver(rysuj).observe(ramka);
    return ramka;
}

/** Ranking poziomy; każdy wiersz jest przyciskiem zawężającym widok. */
export function ranking(wiersze, miara, format, klik, ile = 8) {
    const lista = wiersze.filter((w) => w[miara]).sort((a, b) => b[miara] - a[miara]);
    if (!lista.length) return el('p', { class: 'pusto' }, 'Brak danych w tym okresie.');
    const maks = lista[0][miara];
    return el('div', { class: 'ranking' }, lista.slice(0, ile).map((w) => {
        const opisy = [w.nazwa, w.przed && `poprzednio ${format(w.przed[miara] || 0)} (${zmiana(w[miara], w.przed[miara])})`].filter(Boolean);
        return el('button', {
            type: 'button', onclick: () => { ukryjPodpowiedz(); klik(w); },
            onpointermove: (e) => pokazPodpowiedz(e, format(w[miara]), opisy), onpointerleave: ukryjPodpowiedz,
            onfocus: (e) => pokazPodpowiedz(e, format(w[miara]), opisy), onblur: ukryjPodpowiedz,
        },
        el('span', { class: 'nazwa' }, w.nazwa),
        el('span', {}, el('span', { class: 'pasek', style: { width: `${w[miara] / maks * 100}%` } })),
        el('span', { class: 'liczba' }, format(w[miara])));
    }));
}

/**
 * Tabela sortowana kliknięciem w nagłówek.
 * kolumny: [{klucz, nazwa, format, opis?, tekst?, wartosc?}]; `glowna` dostaje pasek i kolumnę „Zmiana”.
 */
export function tabela(wiersze, kolumny, { glowna, klik, pod, nazwa = 'Nazwa', limit = 15 } = {}) {
    const pudelko = el('div');
    const porownanie = glowna && wiersze.some((w) => w.przed);
    const pelne = [{ klucz: 'nazwa', nazwa, tekst: true }, ...kolumny];
    if (porownanie) {
        const g = kolumny.findIndex((k) => k.klucz === glowna);
        pelne.splice(g + 2, 0, {
            klucz: 'zmiana', nazwa: 'Zmiana', opis: `${kolumny[g].nazwa}: względem okresu porównawczego`,
            wartosc: (w) => (w[glowna] || 0) - (w.przed?.[glowna] || 0),
            pokaz: (w) => zmiana(w[glowna], w.przed?.[glowna]),
        });
    }
    const wartosc = (w, k) => (k.wartosc ? k.wartosc(w) : w[k.klucz]);
    let sort = glowna || kolumny[0].klucz;
    let malejaco = true;
    let wszystkie = false;
    const maks = Math.max(...wiersze.map((w) => w[glowna] || 0), 1);

    const rysuj = () => {
        const kol = pelne.find((k) => k.klucz === sort);
        const lista = [...wiersze].sort((a, b) => {
            const [x, y] = [wartosc(a, kol), wartosc(b, kol)];
            const wynik = kol.tekst ? String(x ?? '').localeCompare(String(y ?? ''), 'pl') : (x ?? -Infinity) - (y ?? -Infinity);
            return malejaco ? -wynik : wynik;
        });
        const widoczne = wszystkie ? lista : lista.slice(0, limit);
        const naglowki = pelne.map((k) => el('th', { scope: 'col', class: k.tekst && 'tekst', 'aria-sort': k.klucz === sort && (malejaco ? 'descending' : 'ascending') },
            el('button', {
                type: 'button', title: k.opis,
                onclick: () => {
                    malejaco = k.klucz === sort ? !malejaco : !k.tekst;
                    sort = k.klucz;
                    rysuj();
                },
            }, k.nazwa, k.klucz === sort ? (malejaco ? ' ↓' : ' ↑') : '')));
        const komorka = (w, k) => {
            if (k.klucz === 'nazwa') {
                const tresc = klik ? el('button', { class: 'wejdz', type: 'button', onclick: () => klik(w) }, w.nazwa) : w.nazwa;
                const dopisek = pod?.(w);
                return el('td', { title: w.nazwa }, tresc, dopisek && el('span', { class: 'pod' }, dopisek));
            }
            const tekst = k.pokaz ? k.pokaz(w) : (k.format || String)(wartosc(w, k) ?? (k.tekst ? '' : null));
            return el('td', { class: k.tekst && 'tekst' }, tekst,
                k.klucz === glowna && w[glowna] > 0 && el('span', { class: 'pasek', style: { width: `${(w[glowna] || 0) / maks * 100}%` } }));
        };
        pudelko.replaceChildren(
            el('div', { class: 'przewijana' }, el('table', {},
                el('thead', {}, el('tr', {}, naglowki)),
                el('tbody', {}, widoczne.map((w) => el('tr', {}, pelne.map((k) => komorka(w, k))))))),
            lista.length > limit ? el('button', {
                class: 'wiecej', type: 'button', onclick: () => { wszystkie = !wszystkie; rysuj(); },
            }, wszystkie ? 'Pokaż mniej' : `Pokaż wszystkie (${lista.length})`) : '');
    };
    if (!wiersze.length) return el('p', { class: 'pusto' }, 'Brak danych dla tych filtrów.');
    rysuj();
    return pudelko;
}
