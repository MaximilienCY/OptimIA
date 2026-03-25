import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from scipy.stats import norm
from scipy.optimize import brentq


st.set_page_config(page_title="Options Dashboard", layout="wide")
st.title("📊 Options Dashboard")

# ─────────────────────────────────────────
# CHARGEMENT
# ─────────────────────────────────────────
@st.cache_data
def load_data():
    df = pd.read_csv("options.csv", sep=";")
    df["date"] = pd.to_datetime(df["date"])
    for col in ["iv", "delta", "gamma", "theta", "vega"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df["spread"] = df["ask"] - df["bid"]
    return df

df = load_data()

# ─────────────────────────────────────────
# NAVIGATION
# ─────────────────────────────────────────
page = st.sidebar.radio(
    "📂 Vue",
    ["📈 Bid/Ask & Liquidité", "📋 Option Chain", "⏱️ Time Series", "📉 Volatilité Implicite"]
)


tickers = sorted(df["ticker"].unique())
selected_ticker = st.sidebar.selectbox("Ticker", tickers)
dates = sorted(df["date"].unique())

# ═════════════════════════════════════════
# VUE 1 : BID/ASK & LIQUIDITÉ (ancienne vue)
# ═════════════════════════════════════════
if page == "📈 Bid/Ask & Liquidité":

    selected_side = st.sidebar.radio("Type", ["call", "put"])
    selected_date = st.sidebar.selectbox("Date", dates, format_func=lambda x: str(x)[:10])

    filtered = df[
        (df["ticker"] == selected_ticker) &
        (df["side"] == selected_side) &
        (df["date"] == selected_date)
    ].copy()

    if filtered.empty:
        st.warning("Aucune donnée pour cette sélection.")
        st.stop()

    spot = filtered["underlyingPrice"].iloc[0]
    st.markdown(f"### {selected_ticker} · {selected_side.upper()} · {str(selected_date)[:10]}")
    st.markdown(f"Prix spot : **{spot:.2f} $**")

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Volume total", f"{filtered['volume'].sum():,.0f}")
    c2.metric("Open Interest", f"{filtered['openInterest'].sum():,.0f}")
    c3.metric("Spread moyen", f"{filtered['spread'].mean():.3f} $")
    c4.metric("Strikes ITM", int(filtered['inTheMoney'].sum()))

    st.divider()

    # Bid / Ask / Mid
    fig1 = go.Figure()
    fig1.add_trace(go.Scatter(x=filtered["strike"], y=filtered["bid"],
                              mode="lines+markers", name="Bid", line=dict(color="tomato")))
    fig1.add_trace(go.Scatter(x=filtered["strike"], y=filtered["ask"],
                              mode="lines+markers", name="Ask", line=dict(color="seagreen")))
    fig1.add_trace(go.Scatter(x=filtered["strike"], y=filtered["mid"],
                              mode="lines", name="Mid", line=dict(color="royalblue", dash="dash")))
    fig1.add_vline(x=spot, line_dash="dot", line_color="orange",
                   annotation_text=f"Spot {spot:.2f}")
    fig1.update_layout(title="Bid / Ask / Mid par Strike",
                       xaxis_title="Strike", yaxis_title="Prix ($)")
    st.plotly_chart(fig1, use_container_width=True)

    # Spread
    fig2 = px.bar(filtered, x="strike", y="spread",
                  color="inTheMoney",
                  color_discrete_map={True: "steelblue", False: "lightgray"},
                  title="Spread Bid/Ask par Strike (bleu = ITM)",
                  labels={"spread": "Spread ($)", "strike": "Strike"})
    st.plotly_chart(fig2, use_container_width=True)

    # OI & Volume
    ca, cb = st.columns(2)
    with ca:
        fig3 = px.bar(filtered, x="strike", y="openInterest",
                      title="Open Interest", labels={"openInterest": "OI"})
        st.plotly_chart(fig3, use_container_width=True)
    with cb:
        fig4 = px.bar(filtered, x="strike", y="volume",
                      title="Volume", color_discrete_sequence=["coral"])
        st.plotly_chart(fig4, use_container_width=True)

    # Intrinsic vs Extrinsic
    fig5 = go.Figure()
    fig5.add_trace(go.Bar(x=filtered["strike"], y=filtered["intrinsicValue"], name="Intrinsèque"))
    fig5.add_trace(go.Bar(x=filtered["strike"], y=filtered["extrinsicValue"], name="Extrinsèque"))
    fig5.update_layout(barmode="stack", title="Valeur Intrinsèque vs Extrinsèque",
                       xaxis_title="Strike", yaxis_title="Valeur ($)")
    st.plotly_chart(fig5, use_container_width=True)

    with st.expander("📋 Données brutes"):
        st.dataframe(filtered[["optionSymbol", "strike", "bid", "ask", "spread",
                                "volume", "openInterest", "inTheMoney",
                                "intrinsicValue", "extrinsicValue"]].reset_index(drop=True),
                     use_container_width=True)


# ═════════════════════════════════════════
# VUE 2 : OPTION CHAIN (style Bloomberg)
# ═════════════════════════════════════════
elif page == "📋 Option Chain":

    selected_date = st.sidebar.selectbox("Date", dates, format_func=lambda x: str(x)[:10])

    calls = df[(df["ticker"] == selected_ticker) &
               (df["side"] == "call") &
               (df["date"] == selected_date)].copy()
    puts  = df[(df["ticker"] == selected_ticker) &
               (df["side"] == "put") &
               (df["date"] == selected_date)].copy()

    if calls.empty or puts.empty:
        st.warning("Données insuffisantes.")
        st.stop()

    spot = calls["underlyingPrice"].iloc[0]
    dte  = int(calls["dte"].iloc[0])

    st.markdown(f"### Option Chain — {selected_ticker} · {str(selected_date)[:10]}")

    # ── 3 métriques dont le spot bien visible ──
    k1, k2, k3 = st.columns(3)
    k1.metric("💰 Prix Spot", f"{spot:.2f} $",
              help="underlyingPrice : prix du sous-jacent au moment du snapshot")
    k2.metric("📅 Expiration", "20 mars 2026")
    k3.metric("⏱️ DTE", f"{dte} jours")

    st.caption("🔵 Lignes bleues = ITM  |  🟡 Ligne dorée = strike ATM (le plus proche du spot)")

    # ── Merge calls + puts ──
    chain = pd.merge(
        calls[["strike", "bid", "ask", "mid", "volume", "openInterest", "intrinsicValue", "extrinsicValue"]],
        puts[["strike",  "bid", "ask", "mid", "volume", "openInterest"]],
        on="strike", suffixes=("_call", "_put")
    ).sort_values("strike").reset_index(drop=True)

    chain_display = chain[[
        "bid_put", "ask_put", "volume_put", "openInterest_put",
        "strike",
        "openInterest_call", "volume_call", "bid_call", "ask_call"
    ]].copy()

    chain_display.columns = [
        "Bid (Put)", "Ask (Put)", "Vol (Put)", "OI (Put)",
        "⚡ STRIKE",
        "OI (Call)", "Vol (Call)", "Bid (Call)", "Ask (Call)"
    ]

    for col in chain_display.columns:
        if col != "⚡ STRIKE":
            chain_display[col] = chain_display[col].round(2)

    # Strike ATM = le plus proche du spot
    atm_strike = min(chain["strike"], key=lambda x: abs(x - spot))

    def color_row(row):
        s = row["⚡ STRIKE"]
        if s == atm_strike:
            return ["background-color: #7a5c00; color: white"] * len(row)
        elif s < spot:   # ITM pour les calls
            return ["background-color: #1a3a5c; color: white"] * len(row)
        elif s > spot:   # ITM pour les puts
            return ["background-color: #1a3a5c; color: white"] * len(row)
        return [""] * len(row)

    st.dataframe(
        chain_display.style.apply(color_row, axis=1),
        use_container_width=True,
        height=600
    )

    st.divider()

    # ── Graphique OI miroir ──
    fig_chain = go.Figure()
    fig_chain.add_trace(go.Bar(x=chain["strike"], y=chain["openInterest_call"],
                               name="OI Calls", marker_color="seagreen", opacity=0.8))
    fig_chain.add_trace(go.Bar(x=chain["strike"], y=-chain["openInterest_put"],
                               name="OI Puts", marker_color="tomato", opacity=0.8))
    fig_chain.add_vline(x=spot, line_dash="dot", line_color="orange",
                        annotation_text=f"Spot {spot:.2f} $",
                        annotation_position="top right")
    fig_chain.update_layout(barmode="relative",
                            title="Profil Open Interest — Calls (↑) vs Puts (↓)",
                            xaxis_title="Strike", yaxis_title="Open Interest")
    st.plotly_chart(fig_chain, use_container_width=True)

    # ── Graphique Volume miroir ──
    fig_vol = go.Figure()
    fig_vol.add_trace(go.Bar(x=chain["strike"], y=chain["volume_call"],
                             name="Volume Calls", marker_color="cornflowerblue", opacity=0.8))
    fig_vol.add_trace(go.Bar(x=chain["strike"], y=-chain["volume_put"],
                             name="Volume Puts", marker_color="salmon", opacity=0.8))
    fig_vol.add_vline(x=spot, line_dash="dot", line_color="orange",
                      annotation_text=f"Spot {spot:.2f} $")
    fig_vol.update_layout(barmode="relative",
                          title="Volume du jour — Calls (↑) vs Puts (↓)",
                          xaxis_title="Strike", yaxis_title="Volume")
    st.plotly_chart(fig_vol, use_container_width=True)



# ═════════════════════════════════════════
# VUE 3 : TIME SERIES
# ═════════════════════════════════════════
elif page == "⏱️ Time Series":

    selected_side = st.sidebar.radio("Type", ["call", "put"])

    # Sélection du strike parmi ceux disponibles
    available_strikes = sorted(
        df[(df["ticker"] == selected_ticker) &
           (df["side"] == selected_side)]["strike"].unique()
    )
    selected_strike = st.sidebar.selectbox("Strike", available_strikes)

    ts = df[
        (df["ticker"] == selected_ticker) &
        (df["side"] == selected_side) &
        (df["strike"] == selected_strike)
    ].sort_values("date").copy()

    if ts.empty or ts["date"].nunique() < 2:
        st.warning("Pas assez de données temporelles pour ce contrat.")
        st.stop()

    contract_name = ts["optionSymbol"].iloc[0]
    st.markdown(f"### Time Series — `{contract_name}`")
    st.markdown(f"{selected_ticker} · {selected_side.upper()} · Strike **{selected_strike}**")

    # ── Graphique 1 : Évolution Bid / Ask / Mid ──
    fig_ts1 = go.Figure()
    fig_ts1.add_trace(go.Scatter(x=ts["date"], y=ts["bid"],
                                 mode="lines+markers", name="Bid",
                                 line=dict(color="tomato")))
    fig_ts1.add_trace(go.Scatter(x=ts["date"], y=ts["ask"],
                                 mode="lines+markers", name="Ask",
                                 line=dict(color="seagreen")))
    fig_ts1.add_trace(go.Scatter(x=ts["date"], y=ts["mid"],
                                 mode="lines", name="Mid",
                                 line=dict(color="royalblue", dash="dash")))
    fig_ts1.add_trace(go.Scatter(x=ts["date"], y=ts["underlyingPrice"],
                                 mode="lines", name="Sous-jacent",
                                 line=dict(color="orange", dash="dot"),
                                 yaxis="y2"))
    fig_ts1.update_layout(
        title="Évolution Bid / Ask / Mid (+ prix sous-jacent)",
        xaxis_title="Date",
        yaxis_title="Prix option ($)",
        yaxis2=dict(title="Prix sous-jacent ($)", overlaying="y", side="right"),
        legend=dict(orientation="h")
    )
    st.plotly_chart(fig_ts1, use_container_width=True)

    # ── Graphique 2 : Spread dans le temps ──
    fig_ts2 = px.area(ts, x="date", y="spread",
                      title="Évolution du Spread Bid/Ask",
                      labels={"spread": "Spread ($)", "date": "Date"},
                      color_discrete_sequence=["mediumpurple"])
    st.plotly_chart(fig_ts2, use_container_width=True)

    # ── Graphique 3 : Volume & Open Interest ──
    cA, cB = st.columns(2)
    with cA:
        fig_ts3 = px.bar(ts, x="date", y="volume",
                         title="Volume journalier",
                         color_discrete_sequence=["cornflowerblue"])
        st.plotly_chart(fig_ts3, use_container_width=True)
    with cB:
        fig_ts4 = px.line(ts, x="date", y="openInterest",
                          title="Open Interest",
                          markers=True,
                          color_discrete_sequence=["darkorange"])
        st.plotly_chart(fig_ts4, use_container_width=True)

    # ── Graphique 4 : Valeur intrinsèque vs extrinsèque dans le temps ──
    fig_ts5 = go.Figure()
    fig_ts5.add_trace(go.Bar(x=ts["date"], y=ts["intrinsicValue"],
                             name="Intrinsèque", marker_color="steelblue"))
    fig_ts5.add_trace(go.Bar(x=ts["date"], y=ts["extrinsicValue"],
                             name="Extrinsèque (Time Value)", marker_color="lightcoral"))
    fig_ts5.update_layout(barmode="stack",
                          title="Décomposition Valeur Intrinsèque / Extrinsèque",
                          xaxis_title="Date", yaxis_title="Valeur ($)")
    st.plotly_chart(fig_ts5, use_container_width=True)

    with st.expander("📋 Données brutes time series"):
        st.dataframe(
            ts[["date", "bid", "ask", "mid", "spread", "volume",
                "openInterest", "underlyingPrice",
                "intrinsicValue", "extrinsicValue"]].reset_index(drop=True),
            use_container_width=True
        )

# ═════════════════════════════════════════
# VUE 4 : VOLATILITÉ IMPLICITE (IV Smile)
# ═════════════════════════════════════════
elif page == "📉 Volatilité Implicite":

    # ── Fonctions Black-Scholes ──────────────────────────────────────
    def bs_price(S, K, T, r, sigma, option_type):
        """Prix Black-Scholes d'un call ou put."""
        if T <= 0 or sigma <= 0:
            return 0.0
        d1 = (np.log(S / K) + (r + 0.5 * sigma**2) * T) / (sigma * np.sqrt(T))
        d2 = d1 - sigma * np.sqrt(T)
        if option_type == "call":
            return S * norm.cdf(d1) - K * np.exp(-r * T) * norm.cdf(d2)
        else:
            return K * np.exp(-r * T) * norm.cdf(-d2) - S * norm.cdf(-d1)

    def implied_volatility(market_price, S, K, T, r, option_type):
        """
        Calcule la IV par méthode de Brent (robuste sur tout le domaine de strikes).
        Retourne NaN si pas de solution (option sans liquidité).
        """
        if market_price <= 0 or T <= 0:
            return np.nan
        # Borne basse : valeur intrinsèque
        intrinsic = max(0, S - K) if option_type == "call" else max(0, K - S)
        if market_price <= intrinsic:
            return np.nan
        try:
            iv = brentq(
                lambda sigma: bs_price(S, K, T, r, sigma, option_type) - market_price,
                a=1e-6, b=20.0,   # cherche entre 0.0001% et 2000% de vol
                xtol=1e-6,
                maxiter=500
            )
            return iv
        except (ValueError, RuntimeError):
            return np.nan

    # ── Imports numpy ────────────────────────────────────────────────
    import numpy as np

    # ── Sidebar ──────────────────────────────────────────────────────
    selected_date = st.sidebar.selectbox("Date", dates, format_func=lambda x: str(x)[:10])
    r = st.sidebar.slider(
        "Taux sans risque (r)",
        min_value=0.0, max_value=0.10,
        value=0.043, step=0.001,
        format="%.3f",
        help="Taux Fed Funds actuel ≈ 4.3%"
    )
    show_side = st.sidebar.radio("Afficher", ["call", "put", "les deux"])

    # ── Calcul IV ────────────────────────────────────────────────────
    subset = df[
        (df["ticker"] == selected_ticker) &
        (df["date"] == selected_date)
    ].copy()

    spot = subset["underlyingPrice"].iloc[0]
    dte_days = subset["dte"].iloc[0]
    T = dte_days / 365.0   # maturité en années

    # On utilise le mid price comme prix de marché
    subset["mid"] = (subset["bid"] + subset["ask"]) / 2

    # Filtre : on exclut les options sans liquidité (bid = 0)
    subset = subset[subset["bid"] > 0].copy()

    subset["iv_calc"] = subset.apply(
        lambda row: implied_volatility(
            market_price=row["mid"],
            S=spot,
            K=row["strike"],
            T=T,
            r=r,
            option_type=row["side"]
        ),
        axis=1
    )

    # Convertir en % pour l'affichage
    subset["iv_pct"] = subset["iv_calc"] * 100

    # ── Header ───────────────────────────────────────────────────────
    st.markdown(f"### IV Smile — {selected_ticker} · {str(selected_date)[:10]}")

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("💰 Spot", f"{spot:.2f} $")
    k2.metric("⏱️ T (années)", f"{T:.4f}")
    k3.metric("📈 Taux r", f"{r*100:.1f} %")
    valid_count = subset["iv_calc"].notna().sum()
    k4.metric("✅ IVs calculées", f"{valid_count} / {len(subset)}")

    st.divider()

    # ── Graphique 1 : IV Smile ────────────────────────────────────────
    st.markdown("#### 😊 IV Smile — Volatilité implicite par strike")
    st.caption("En marché normal, la courbe forme un 'smile' ou un 'skew' autour du strike ATM")

    fig_smile = go.Figure()

    colors = {"call": "seagreen", "put": "tomato"}

    sides_to_plot = (
        ["call", "put"] if show_side == "les deux"
        else [show_side]
    )

    for side in sides_to_plot:
        data_side = subset[subset["side"] == side].dropna(subset=["iv_pct"])
        fig_smile.add_trace(go.Scatter(
            x=data_side["strike"],
            y=data_side["iv_pct"],
            mode="lines+markers",
            name=f"IV {side.capitalize()}",
            line=dict(color=colors[side], width=2),
            marker=dict(size=6),
            hovertemplate=(
                "Strike: %{x}<br>"
                "IV: %{y:.1f}%<br>"
                "<extra></extra>"
            )
        ))

    # Ligne verticale = spot
    fig_smile.add_vline(
        x=spot, line_dash="dot", line_color="orange",
        annotation_text=f"Spot {spot:.2f}",
        annotation_position="top right"
    )
    fig_smile.update_layout(
        xaxis_title="Strike",
        yaxis_title="Volatilité Implicite (%)",
        yaxis=dict(ticksuffix="%"),
        legend=dict(orientation="h"),
        hovermode="x unified"
    )
    st.plotly_chart(fig_smile, use_container_width=True)

    # ── Graphique 2 : IV vs Moneyness ─────────────────────────────────
    st.markdown("#### 📐 IV vs Moneyness (S/K)")
    st.caption("Moneyness = Spot / Strike. 1.0 = ATM. Vue normalisée pour comparer différents sous-jacents")

    for side in sides_to_plot:
        data_side = subset[subset["side"] == side].dropna(subset=["iv_pct"]).copy()
        data_side["moneyness"] = spot / data_side["strike"]
        fig_money = go.Figure()
        fig_money.add_trace(go.Scatter(
            x=data_side["moneyness"],
            y=data_side["iv_pct"],
            mode="lines+markers",
            name=f"IV {side}",
            line=dict(color=colors[side])
        ))
        fig_money.add_vline(x=1.0, line_dash="dot", line_color="orange",
                            annotation_text="ATM (S/K=1)")
        fig_money.update_layout(
            title=f"{side.capitalize()}s",
            xaxis_title="Moneyness (Spot / Strike)",
            yaxis_title="IV (%)",
            yaxis=dict(ticksuffix="%")
        )
        st.plotly_chart(fig_money, use_container_width=True)

    # ── Tableau récap ──────────────────────────────────────────────────
    with st.expander("📋 Détail des IVs calculées"):
        display_iv = subset[["optionSymbol", "side", "strike", "bid", "ask",
                              "mid", "iv_pct", "intrinsicValue", "extrinsicValue"]].copy()
        display_iv = display_iv.rename(columns={"iv_pct": "IV calculée (%)"})
        display_iv["IV calculée (%)"] = display_iv["IV calculée (%)"].round(2)
        st.dataframe(display_iv.reset_index(drop=True), use_container_width=True)
