# -*- coding: utf-8 -*-
"""
Приложение для анализа статистики молодёжного первенства ФГР (юниоры до 22 лет).
Источник данных: rushandball.ru (Федерация гандбола России).

Запуск:
    pip install -r requirements.txt
    streamlit run app.py
"""
import re
import time

import pandas as pd
import requests
import streamlit as st
from bs4 import BeautifulSoup

# ---------- Настройки ----------

BASE = "https://rushandball.ru"
TOURNAMENT_URL = f"{BASE}/competitions/12193"  # Первенство России, юниоры до 22 лет
HEADERS = {
    "User-Agent": "Mozilla/5.0 (учебный проект анализа гандбольной статистики)"
}
ПАУЗА = 0.4  # пауза между запросами, чтобы не нагружать сайт

сессия = requests.Session()
сессия.headers.update(HEADERS)

st.set_page_config(
    page_title="Статистика молодёжного первенства",
    page_icon="🤾",
    layout="wide",
)

# ---------- Утилиты ----------


def число(s):
    """'8,9' -> 8.9; '178' -> 178; иначе None."""
    s = s.strip().replace(",", ".").replace("%", "")
    try:
        f = float(s)
        return int(f) if f.is_integer() else f
    except ValueError:
        return None


def та_команда(a, b):
    """Сопоставление названий команд: точное совпадение или вложение."""
    a, b = a.strip().lower(), b.strip().lower()
    return a == b or (len(a) >= 4 and a in b) or (len(b) >= 4 and b in a)


@st.cache_data(ttl=1800, show_spinner=False)
def загрузить(url, **params):
    r = сессия.get(url, params=params or None, timeout=20)
    r.raise_for_status()
    return r.text


def суп(url, **params):
    return BeautifulSoup(загрузить(url, **params), "html.parser")


# ---------- Источники данных ----------


@st.cache_data(ttl=3600)
def список_команд():
    """Список команд турнира со ссылками на их карточки."""
    s = суп(TOURNAMENT_URL)
    команды = {}
    for a in s.select("a[href*='/teams/']"):
        имя = a.get_text(strip=True)
        if имя and имя not in команды:
            команды[имя] = BASE + a["href"].split("?")[0]
    return команды


@st.cache_data(ttl=1800)
def турнирная_таблица():
    """Общая турнирная таблица первенства."""
    s = суп(TOURNAMENT_URL)
    for t in s.find_all("table"):
        заголовки = [th.get_text(strip=True) for th in t.find_all("th")]
        if "Команда" in заголовки and "Забито" in заголовки:
            строки = []
            for tr in t.find_all("tr"):
                ячейки = [c.get_text(strip=True) for c in tr.find_all("td")]
                if len(ячейки) == len(заголовки):
                    строки.append(ячейки)
            if строки:
                return pd.DataFrame(строки, columns=заголовки)
    return pd.DataFrame()


@st.cache_data(ttl=3600)
def параметры_рейтингов():
    """Варианты переключателя рейтингов (бомбардиры, ассистенты, вратари и т.д.).

    Возвращает кортеж вида (имя_параметра, значение, заголовок).
    """
    s = суп(TOURNAMENT_URL)
    найдено = []
    видено = set()
    for sel in s.find_all("select"):
        options = sel.find_all("option")
        if not options or not any("Рейтинг" in o.get_text() for o in options):
            continue
        имя = sel.get("name") or ""
        for o in options:
            значение = o.get("value", "")
            заголовок = o.get_text(strip=True)
            ключ = (имя, значение)
            if ключ in видено or "Рейтинг" not in заголовок:
                continue
            видено.add(ключ)
            найдено.append((имя, значение, заголовок))
    return tuple(найдено)


def таблицы_игроков(s):
    """Таблицы со статистикой игроков: [(заголовки, строки)]."""
    результат = []
    for t in s.find_all("table"):
        заголовки = [th.get_text(strip=True) for th in t.find_all("th")]
        if "Игрок" not in заголовки or "Команда" not in заголовки:
            continue
        строки = []
        for tr in t.find_all("tr"):
            ячейки = [c.get_text(strip=True) for c in tr.find_all(["td", "th"])]
            if len(ячейки) >= max(len(заголовки), 3):
                строки.append(ячейки)
        if строки:
            результат.append((заголовки, строки))
    return результат


@st.cache_data(ttl=1800, show_spinner=False)
def статистика_команды(имя_команды, параметры):
    """Собирает статистику всех игроков команды по всем рейтингам турнира."""
    acc = {}  # имя игрока -> {рейтинг: {колонка: значение}}
    прогресс = st.progress(0.0, text="Собираю рейтинги...")
    всего = max(len(параметры), 1)
    for i, (имя_парам, значение, заголовок) in enumerate(параметры):
        if имя_парам and значение:
            s = суп(TOURNAMENT_URL, **{имя_парам: значение})
        else:
            s = суп(TOURNAMENT_URL)
        for заголовки, строки in таблицы_игроков(s):
            try:
                i_игрок = заголовки.index("Игрок")
                i_команда = заголовки.index("Команда")
            except ValueError:
                continue
            for строка in строки[1:]:
                if len(строка) <= i_команда:
                    continue
                if not та_команда(строка[i_команда], имя_команды):
                    continue
                имя = строка[i_игрок].strip()
                if not имя:
                    continue
                блок = acc.setdefault(имя, {}).setdefault(заголовок, {})
                for j in range(i_команда + 1, len(строка)):
                    подзаг = заголовки[j] if j < len(заголовки) else ""
                    if not подзаг or подзаг == "№":
                        continue
                    зн = число(строка[j])
                    if зн is not None:
                        блок[подзаг] = зн
        прогресс.progress((i + 1) / всего, text=f"Рейтинг {i + 1} из {всего}: {заголовок}")
        time.sleep(ПАУЗА)
    прогресс.empty()
    return acc


# ---------- Отображение ----------


def в_таблицу(acc):
    """Сводный DataFrame: игрок -> показатели по всем рейтингам."""
    строки = []
    for имя, рейтинги in acc.items():
        строка = {"Игрок": имя}
        матчей = None
        for заголовок, блок in рейтинги.items():
            значение = блок.get("Всего")
            if значение is None:
                числовые = [v for k, v in блок.items() if k not in ("В среднем", "Игр")]
                значение = числовые[-1] if числовые else None
            if значение is not None:
                строка[заголовок] = значение
            if isinstance(блок.get("Игр"), (int, float)):
                матчей = блок["Игр"]
        строка["Матчей"] = матчей
        строки.append(строка)
    df = pd.DataFrame(строки)
    колонка_сортировки = next(
        (c for c in df.columns if "бомбардир" in c.lower() and "7-метров" not in c.lower()),
        None,
    )
    if колонка_сортировки:
        df = df.sort_values(колонка_сортировки, ascending=False)
    колонки = ["Игрок", "Матчей"] + [c for c in df.columns if c not in ("Игрок", "Матчей")]
    return df[колонки]


def главная():
    st.title("🤾 Статистика молодёжного первенства")
    st.caption("Данные: Федерация гандбола России, rushandball.ru")

    команды = список_команд()
    if not команды:
        st.error("Не удалось загрузить список команд. Проверьте интернет и обновите страницу.")
        return

    с_боковой_панелью = st.sidebar
    выбранная = с_боковой_панелью.selectbox("Команда", sorted(команды))
    с_боковой_панелью.button("🔄 Обновить данные")
    с_боковой_панелью.markdown(
        f"[Карточка команды на сайте ФГР]({команды[выбранная]})"
    )

    # Турнирная таблица: строка выбранной команды
    таблица = турнирная_таблица()
    if not таблица.empty:
        строка_команды = таблица[
            таблица["Команда"].apply(lambda x: та_команда(x, выбранная))
        ]
        if not строка_команды.empty:
            st.subheader(f"Место в турнирной таблице: {строка_команды.iloc[0]['Команда']}")
            st.dataframe(строка_команды, hide_index=True, use_container_width=True)

    # Статистика игроков
    параметры = параметры_рейтингов()
    if параметры:
        st.info(f"Рейтингов для сбора: {len(параметры)}. Это может занять около минуты.")
    acc = статистика_команды(выбранная, параметры or (("", "", "Основная таблица"),))

    if not acc:
        st.warning(
            "В рейтингах пока нет игроков этой команды. "
            "Возможно, статистика ещё не набрана — попробуйте позже или другую команду."
        )
        return

    df = в_таблицу(acc)
    st.subheader(f"Статистика игроков: {выбранная}")
    st.dataframe(df, hide_index=True, use_container_width=True, height=600)

    st.download_button(
        "💾 Скачать в CSV",
        df.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"{выбранная}_статистика.csv",
        mime="text/csv",
    )

    with st.expander("Что означает каждый рейтинг"):
        st.markdown(
            "\n".join(
                f"- **{заголовок}** — берётся со страницы турнира ФГР"
                for _, _, заголовок in параметры
            )
        )


if __name__ == "__main__":
    главная()
