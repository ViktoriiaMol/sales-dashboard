"""Дашборд продаж интернет-магазина. Запуск: streamlit run app.py"""

# ===== 1. Импорт библиотек =====
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import streamlit as st

# Папка, где лежит app.py: CSV-файлы ищем рядом с ним
DATA_DIR = Path(__file__).parent
WEEKDAYS = ["Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс"]

st.set_page_config(page_title="Анализ продаж", layout="wide")


# ===== 2. Загрузка данных =====
@st.cache_data
def load_data():
    """Читает три CSV-файла в DataFrame."""
    orders = pd.read_csv(DATA_DIR / "orders.csv")
    users = pd.read_csv(DATA_DIR / "users.csv")
    items = pd.read_csv(DATA_DIR / "items.csv")
    return orders, users, items


# ===== 3. Объединение таблиц =====
def merge_data(orders, users, items):
    """orders + users (по user_id) + items (по item_id).

    how="left" сохраняет все заказы, даже если пользователь или товар не найден.
    """
    df = orders.merge(users, on="user_id", how="left")
    return df.merge(items, on="item_id", how="left")


# ===== 4. Очистка данных =====
def clean_data(df):
    """Обрабатывает пропуски, приводит типы, считает выручку."""
    df = df.copy()

    # Приведение типов: даты и числа
    for col in ["order_date", "registration_date"]:
        df[col] = pd.to_datetime(df[col], errors="coerce")
    for col in ["quantity", "price_per_unit", "base_price"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    # Без даты, количества или цены заказ нельзя учесть в расчётах, поэтому удаляем
    df = df.dropna(subset=["order_date", "quantity", "price_per_unit"])

    # Пропуски в текстовых колонках заполняем значением "Unknown"
    text_cols = ["user_name", "city", "user_segment", "item_name", "category", "supplier"]
    df[text_cols] = df[text_cols].fillna("Unknown")

    df["quantity"] = df["quantity"].astype(int)
    # Выручка считается по фактической цене продажи из заказа, а не по base_price
    df["revenue"] = df["quantity"] * df["price_per_unit"]
    return df


def money(value):
    """12345.6 -> '12 345.60 ₽'"""
    return f"{value:,.2f} ₽".replace(",", " ")


orders, users, items = load_data()
merged = merge_data(orders, users, items)
missing = merged.isnull().sum()  # проверка пропусков до очистки
df = clean_data(merged)

# ===== 5. Дашборд =====
st.title("📊 Анализ продаж интернет-магазина")

tab_raw, tab_kpi, tab_viz, tab_concl = st.tabs(
    ["Сырые данные", "Ключевые показатели", "Визуализация", "Аналитические выводы"]
)

# ----- 5.1 Сырые данные с фильтрами -----
with tab_raw:
    st.subheader("Объединённая таблица")

    col1, col2 = st.columns(2)
    min_date = df["order_date"].min().date()
    max_date = df["order_date"].max().date()
    period = col1.date_input(
        "Период заказов", (min_date, max_date), min_value=min_date, max_value=max_date
    )
    categories = sorted(df["category"].unique())
    selected = col2.multiselect("Категории", categories, default=categories)

    # Пока выбрана только одна дата, показываем этот один день
    start, end = period[0], period[-1]
    filtered = df[
        df["order_date"].dt.date.between(start, end) & df["category"].isin(selected)
    ]
    st.dataframe(filtered, hide_index=True)
    st.caption(f"Показано строк: {len(filtered)} из {len(df)}")

    with st.expander("Проверка качества данных"):
        st.write("Пропуски после объединения (isnull().sum()):")
        st.dataframe(missing.rename("пропусков"))
        st.write("Типы колонок после очистки:")
        st.dataframe(df.dtypes.astype(str).rename("тип"))

# ----- 5.2 Ключевые показатели -----
total_orders = df["order_id"].nunique()
total_revenue = df["revenue"].sum()
unique_users = df["user_id"].nunique()
avg_check = total_revenue / total_orders

with tab_kpi:
    st.subheader("Ключевые показатели за весь период")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Количество заказов", total_orders)
    c2.metric("Общая выручка", money(total_revenue))
    c3.metric("Уникальных пользователей", unique_users)
    c4.metric("Средний чек", money(avg_check))

# ----- 5.3 Визуализация -----
top_items = df.groupby("item_name")["revenue"].sum().nlargest(10)
by_category = df.groupby("category")["revenue"].sum().sort_values(ascending=False)
# reindex гарантирует порядок Пн-Вс, даже если в какой-то день заказов не было
by_weekday = (
    df.groupby(df["order_date"].dt.dayofweek)["order_id"]
    .nunique()
    .reindex(range(7), fill_value=0)
)
by_weekday.index = WEEKDAYS


def bar_chart(series, title, xlabel="", ylabel="", horizontal=False, fmt="{:,.0f}"):
    """Рисует столбчатую диаграмму с подписями значений и выводит её в Streamlit."""
    fig, ax = plt.subplots(figsize=(10, 5))
    if horizontal:
        # [::-1] - чтобы самый большой столбец был сверху
        bars = ax.barh(series.index[::-1], series.values[::-1])
        ax.margins(x=0.1)
    else:
        bars = ax.bar(series.index, series.values)
        ax.margins(y=0.1)
    ax.bar_label(bars, fmt=lambda v: fmt.format(v).replace(",", " "), padding=3)
    ax.set(title=title, xlabel=xlabel, ylabel=ylabel)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    st.pyplot(fig)
    plt.close(fig)  # освобождаем память


with tab_viz:
    st.subheader("Топ-10 товаров по выручке")
    bar_chart(top_items, "Топ-10 товаров", xlabel="Выручка, ₽", horizontal=True)

    st.subheader("Выручка по категориям")
    share = by_category / total_revenue * 100
    bar_chart(share, "Доля категорий в общей выручке", xlabel="Доля, %",
              horizontal=True, fmt="{:.1f}%")

    st.subheader("Количество заказов по дням недели")
    bar_chart(by_weekday, "Заказы по дням недели", ylabel="Заказов", fmt="{:.0f}")

# ----- 5.4 Аналитические выводы (числа считаются из данных) -----
# Сколько раз каждый день недели встречается в периоде, чтобы сравнивать честно
all_days = pd.date_range(df["order_date"].min().normalize(),
                         df["order_date"].max().normalize())
day_count = pd.Series(all_days.dayofweek).value_counts().reindex(range(7), fill_value=0)
day_count.index = WEEKDAYS
per_day = by_weekday / day_count.replace(0, float("nan"))

top3_share = top_items.head(3).sum() / total_revenue * 100
city = df.groupby("city")["revenue"].sum().sort_values(ascending=False)
price_ratio = df["base_price"] / df["price_per_unit"]

with tab_concl:
    st.subheader("Выводы")
    st.markdown(f"""
1. **Основную выручку даёт категория «{by_category.index[0]}»**: {money(by_category.iloc[0])},
   это {by_category.iloc[0] / total_revenue:.1%} всей выручки. Следующая категория,
   «{by_category.index[1]}», даёт {by_category.iloc[1] / total_revenue:.1%}.
2. **Лидер продаж по выручке — {top_items.index[0]}**: {money(top_items.iloc[0])}.
   Три первых товара вместе дают {top3_share:.1f}% выручки.
3. **По дням недели больше всего заказов в {by_weekday.idxmax()}** ({by_weekday.max()}),
   но это связано с длиной периода ({len(all_days)} дней): часть дней недели
   встречается дважды. В среднем за один день получается от {per_day.min():.1f}
   до {per_day.max():.1f} заказа, поэтому выраженного недельного пика нет.
4. **Крупнейший город по выручке — {city.index[0]}**: {city.iloc[0] / total_revenue:.1%}.
""")

    st.subheader("Ограничения данных")
    st.markdown(f"""
- Всего {total_orders} заказов за {len(all_days)} дней: выборка мала для прогнозов.
- Цена продажи `price_per_unit` ниже каталожной `base_price` в
  {price_ratio.min():.1f}–{price_ratio.max():.1f} раза. Это стоит уточнить
  у владельца данных. Выручка здесь посчитана по `price_per_unit`.
""")
