# -*- coding: utf-8 -*-
"""
Статистика молодёжного первенства ФГР.
Выбираем команду -> таблица игроков + карточки аналитики (зоны, советы).

Запуск:  streamlit run app.py
"""
import re
import time

import requests
import pandas as pd
import streamlit as st
from bs4 import BeautifulSoup

BASE = "https://rushandball.ru"
HEADERS = {"User-Agent": "Mozilla/5.0 (handball-stats-app; личный проект)"}
PAUSE = 0.4          # пауза между запросами, чтобы не нагружать сайт
TOURNAMENT_ID = 12193  # id страницы первенства; если раздел другой - поменяйте

st.set_page_config(page_title="Гандбол: статистика", page_icon="🤾", layout="wide")
st.title("🤾 Молодёжное первенство — статистика игроков")

# ---------------- Загрузка страниц ----------------

@st.cache_data(ttl=1800, show_spinner=False)
def скачать(url: str) -> str:
    r = requests.get(url, headers=HEADERS, timeout=15)
    r.raise_for_status()
    return r.text

@st.cache_data(ttl=1800, show_spinner=False)
def таблицы_страницы(url: str):
    """Все таблицы страницы вместе с ближайшим заголовком над ними."""
    soup = BeautifulSoup(скачать(url), "html.parser")
    результат = []
    for таб in soup.find_all("table"):
        # ищем заголовок выше таблицы
        заголовок = ""
        prev = таб.find_previous(["h1", "h2", "h3", "h4", "th"])
        if prev:
            заголовок = prev.get_text(" ", strip=True)
        строки = []
        for tr in таб.find_all("tr"):
            ячейки = [c.get_text(" ", strip=True) for c in tr.find_all(["th", "td"])]
            if ячейки:
                строки.append(ячейки)
        if len(строки) >= 2:
            результат.append((заголовок, строки))
    return результат

def в_df(строки):
    """Список строк -> DataFrame с выровненной шапкой."""
    ширина = max(len(r) for r in строки)
    шапка = строки[0] + [f"колонка{i}" for i in range(len(строки[0]), ширина)]
    тело = [r + [""] * (ширина - len(r)) for r in строки[1:]]
    df = pd.DataFrame(тело, columns=шапка)
    return df.drop_duplicates(subset=шапка[0])

def число(x):
    try:
        return float(str(x).replace(",", "."))
    except (ValueError, TypeError):
        return None

def найти_колонку(df, шаблон):
    for c in df.columns:
        if re.search(шаблон, str(c), re.I):
            return c
    return None

# ---------------- Сбор данных по турниру ----------------

@st.cache_data(ttl=1800, show_spinner=True)
def собрать_турнир():
    url = f"{BASE}/competitions/{TOURNAMENT_ID}"
    таблицы = таблицы_страницы(url)

    турнирная = None
    рейтинги = {}   # название рейтинга -> DataFrame

    for заголовок, строки in таблицы:
        df = в_df(строки)
        if df.shape[1] < 2:
            continue
        колонка_имён = df.columns[0]
        низ = " ".join(str(v) for v in df[колонка_имён].head(3)).lower()
        если_турнирная = re.search(r"команд|очк", " ".join(df.columns), re.I)
        if турнирная is None and (если_турнирная or "и" in низ and "команд" in низ):
            турнирная = df
            continue
        рейтинги[заголовок or f"Рейтинг {len(рейтинги) + 1}"] = df
    if турнирная is None and таблицы:
        # резерв: первая подходящая таблица
        for заголовок, строки in таблицы:
            df = в_df(строки)
            if df.shape[1] >= 4:
                турнирная = df
                break
    return турнирная, рейтинги

def список_команд(турнирная):
    """Названия команд из турнирной таблицы."""
    if турнирная is None:
        return []
    команды = set()
    for колонка in турнирная.columns:
        for v in турнирная[колонка]:
            v = str(v).strip()
            if 3 < len(v) < 40 and not число(v) and v.lower() not in {"команда", "игрок"}:
                команды.add(v)
    return sorted(команды)

@st.cache_data(ttl=1800, show_spinner=True)
def игроки_команды(рейтинги: dict, команда: str):
    """Собирает по игрокам все числа из всех рейтингов."""
    игроки = {}
    for название_рейтинга, df in рейтинги.items():
        колонка_имён = df.columns[0]
        кол_команды = найти_колонку(df, r"команд")
        for _, строка in df.iterrows():
            имя = str(строка[колонка_имён]).strip()
            if not имя or число(имя) is not None:
                continue
            если_команда = str(строка[кол_команды]).strip() if кол_команды else ""
            if кол_команды and команда and not в_строке(если_команда, команда):
                continue
            record = игроки.setdefault(имя, {"рейтинги": {}})
            record["рейтинги"][название_рейтинга] = {
                str(c): строка[c] for c in df.columns if c != колонка_имён
            }
    return игроки

def в_строке(где, что):
    return что.lower() in (где or "").lower()

# ---------------- Карточки аналитики ----------------

CSS = """
<style>
.hb-wrap {display: flex; flex-wrap: wrap; gap: 12px;}
.hb-card {background: #fff; border: 1px solid #e5e7eb; border-radius: 12px;
          padding: 12px 14px; width: 340px; font-family: sans-serif;}
.hb-head {display: flex; align-items: center; gap: 10px;}
.hb-num {background: #2b2d42; color: #fff; border-radius: 8px; min-width: 34px;
         height: 34px; display: flex; align-items: center; justify-content: center;
         font-weight: 700;}
.hb-name {font-weight: 700; font-size: 15px;}
.hb-pos {color: #6b7280; font-size: 12px;}
.hb-pct {margin-left: auto; text-align: right; font-weight: 700; font-size: 17px;
         color: #c0392b;}
.hb-pct small {display: block; font-weight: 400; color: #9ca3af; font-size: 11px;}
.hb-grid {display: grid; grid-template-columns: repeat(3, 1fr); gap: 3px;
          margin: 10px 0; width: 170px; float: left;}
.hb-cell {color: #fff; text-align: center; padding: 8px 2px; border-radius: 4px;
          font-size: 11px; font-weight: 600;}
.hb-facts {margin-left: 180px; font-size: 12px; color: #374151;}
.hb-facts b {color: #111827;}
.hb-tip {clear: both; margin-top: 8px; font-size: 12px;}
.hb-tip span {color: #c0392b; font-weight: 700; font-size: 10px;
              letter-spacing: 0.5px; margin-right: 6px;}
</style>
"""

def цвет_зоны(голы, броски):
    if not броски:
        return "#f3f4f6"
    p = min(голы / броски, 1.0)
    r = int(243 + p * (192 - 243))
    g = int(244 + p * (57 - 244))
    b = int(246 + p * (43 - 246))
    return f"rgb({r},{g},{b})"

def советы(зоны):
    с_бросками = {z: d for z, d in зоны.items() if d["броски"] >= 3}
    if not с_бросками:
        return "Пока мало данных по зонам.", ""
    самая_частая = max(с_бросками, key=lambda z: с_бросками[z]["броски"])
    самая_точная = max(с_бросками,
                       key=lambda z: с_бросками[z]["голы"] / с_бросками[z]["броски"])
    d, t = с_бросками[самая_частая], с_бросками[самая_точная]
    защиты = (f"Основной объём бросков — {самая_частая.lower()} "
              f"({d['голы']} из {d['броски']}). Сужайте эту зону.")
    вратарю = (f"{самая_точная}: реализация "
               f"{t['голы'] / t['броски']:.0%} ({t['голы']}/{t['броски']}). "
               f"Ждите бросков оттуда.")
    return защиты, вратарю

def карточка_игрока(игрок):
    зоны = игрок.get("зоны", {})
    голы, броски = игрок.get("голы", 0), игрок.get("броски", 0)
    pct = f"{голы / броски:.0%}" if броски else "—"
    клетки = "".join(
        f'<div class="hb-cell" style="background:{цвет_зоны(d["голы"], d["броски"])}">'
        f'{d["голы"]}/{d["броски"]}</div>'
        for d in зоны.values()
    ) or '<div class="hb-cell" style="background:#f3f4f6;color:#9ca3af">нет данных по зонам</div>'
    защиты, вратарю = советы(зоны)
    матчей = игрок.get("матчей", "?")
    return f"""
    <div class="hb-card">
      <div class="hb-head">
        <div class="hb-num">{игрок.get('номер', '')}</div>
        <div><div class="hb-name">{игрок['имя']}</div>
        <div class="hb-pos">{игрок.get('амплуа', '')} · {матчей} матч.</div></div>
        <div class="hb-pct">{pct}<small>{голы}/{броски}</small></div>
      </div>
      <div class="hb-grid">{клетки}</div>
      <div class="hb-facts"><b>Главные цифры:</b> {голы / max(матчей or 1, 1):.1f} гола за матч.</div>
      <div class="hb-tip"><span>ЗАЩИТЕ</span>{защиты}</div>
      <div class="hb-tip"><span>ВРАТАРЮ</span>{вратарю}</div>
    </div>
    """

def показать_карточки(игроки):
    st.markdown(CSS, unsafe_allow_html=True)
    if not игроки:
        st.info("Нет данных для карточек.")
        return
    html = '<div class="hb-wrap">' + "".join(карточка_игрока(i) for i in игроки) + "</div>"
    st.markdown(html, unsafe_allow_html=True)

# ---------------- Интерфейс ----------------

турнирная, рейтинги = собрать_турнир()

if not рейтинги and турнирная is None:
    st.warning("Не удалось прочитать таблицы со страницы турнира. "
               "Проверьте TOURNAMENT_ID или пришлите скриншот ошибки.")

with st.sidebar:
    st.header("Настройки")
    команды = список_команд(турнирная)
    if команды:
        команда = st.selectbox("Команда", команды)
    else:
        команда = st.text_input("Команда (введите название)", "")
    if st.button("Обновить данные"):
        st.cache_data.clear()

if команда:
    # строка команды в турнирной таблице
    if турнирная is not None:
        маска = турнирная.apply(
            lambda ряд: ряд.astype(str).str.contains(str(команда), case=False).any(), axis=1)
        if маска.any():
            st.subheader("Место в турнирной таблице")
            st.dataframe(турнирная[маска], use_container_width=True, hide_index=True)

    игроки = игроки_команды(рейтинги, команда)

    st.subheader(f"Статистика игроков: {команда}")
    if игроки:
        ряды = []
        for имя, данные in игроки.items():
            ряд = {"Игрок": имя}
            for название, значения in данные["рейтинги"].items():
                for колонка, значение in значения.items():
                    if колонка not in ряд:
                        ряд[колонка] = значение
            ряды.append(ряд)
        df = pd.DataFrame(ряды)

        кол_голов = найти_колонку(df, r"гол")
        if кол_голов:
            df["_сортировка"] = df[кол_голов].map(число).fillna(-1)
            df = df.sort_values("_сортировка", ascending=False).drop(columns="_сортировка")
        st.dataframe(df, use_container_width=True, hide_index=True)

        # карточки: голы/броски из общих колонок, зоны пока без детализации
        карточки = []
        for _, r in df.iterrows():
            голы = число(r.get(кол_голов, 0)) if кол_голов else 0
            кол_бросков = найти_колонку(df, r"броск")
            броски = число(r.get(кол_бросков, 0)) if кол_бросков else 0
            карточки.append({
                "имя": r["Игрок"],
                "номер": "",
                "амплуа": "",
                "матчей": 0,
                "голы": int(голы or 0),
                "броски": int(броски or 0),
                "зоны": {},
            })
        st.subheader("Карточки игроков")
        показать_карточки(карточки)

        csv = df.to_csv(index=False).encode("utf-8")
        st.download_button("Скачать таблицу (CSV)", csv, "статистика.csv", "text/csv")
    else:
        st.info("Для этой команды пока не нашлось игроков в рейтингах.")

st.caption("Данные: rushandball.ru · обновляются раз в 30 минут")
