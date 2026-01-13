import os
import math
import io

import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns

from shiny import App, ui, render, reactive
import plotly.express as px

# -------------------------
# Load data
# -------------------------
from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent
mortality = pd.read_csv(BASE_DIR / "mortality.csv")

# Clean text columns
mortality["sex"] = mortality["sex"].astype(str).str.strip()
mortality["country"] = mortality["country"].astype(str).str.strip()
mortality["region"] = mortality["region"].astype(str).str.strip()

# Numeric conversions
mortality["year"] = pd.to_numeric(mortality["year"], errors="coerce")
for col in ["premature_deaths", "suicides", "disease_deaths"]:
    mortality[col] = pd.to_numeric(mortality[col], errors="coerce")

# Keep structural fields only; drop metric NAs later per metric
mortality = mortality.dropna(subset=["country", "region", "year", "sex"])

LATEST_YEAR = int(mortality["year"].max())
YEARS = sorted(mortality["year"].astype(int).unique().tolist())

metric_choices = {
    "premature_deaths": "Premature deaths",
    "suicides": "Suicides",
    "disease_deaths": "Disease deaths",
}

regions = sorted(mortality["region"].dropna().unique().tolist())
all_countries = sorted(mortality["country"].dropna().unique().tolist())
sex_choices = ["Both sexes", "Male", "Female"]

# -------------------------
# UI
# -------------------------
app_ui = ui.page_fluid(
    ui.tags.style("""
      :root { --teal: #0c88b8; }

      html, body { height: 100%; margin: 0; }
      .container-fluid { max-width: 100% !important; }

      /* Dashboard grid */
      .grid {
        display: grid;
        grid-template-columns: minmax(220px, 18vw) 1fr;
        grid-template-rows: 1fr 1fr;
        height: calc(100vh - 120px);
        border: 1px solid #cfcfcf;
      }

      .cell {
        border-right: 1px solid #cfcfcf;
        border-bottom: 1px solid #cfcfcf;
        background: #fff;
        overflow: hidden;
        min-height: 0;
      }

      .cell:nth-child(2), .cell:nth-child(4) { border-right: none; }
      .cell:nth-child(3), .cell:nth-child(4) { border-bottom: none; }

      .header {
        background: var(--teal);
        color: #fff;
        font-weight: 700;
        padding: 8px 12px;
        font-size: 22px;
      }

      .kpi-wrap {
        height: calc(100% - 40px);
        display: flex;
        align-items: center;
        justify-content: center;
        font-size: clamp(34px, 6vw, 60px);
        font-weight: 500;
      }

      .left-pad { padding: 10px 12px; }
      .small { font-size: 12px; color: #666; margin-top: 8px; }

      .shiny-plot-output { height: 100%; }
      .shiny-plot-output img { width: 100%; height: 100%; object-fit: contain; }

      /* Download buttons spacing */
      .dl-row { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 10px; }

      /* Map tab */
      .map-controls {
        display: flex;
        gap: 16px;
        flex-wrap: wrap;
        align-items: flex-end;
        margin-bottom: 8px;
      }
      .map-wrap {
        height: calc(100vh - 240px);
        width: 100%;
        border: 1px solid #cfcfcf;
      }
      .map-wrap iframe {
        width: 100%;
        height: 100%;
        border: 0;
      }

      /* Regression tab */
      .reg-controls {
        display: grid;
        grid-template-columns: repeat(4, minmax(220px, 1fr));
        gap: 16px;
        margin-bottom: 10px;
        align-items: end;
      }
      .reg-plot-wrap {
        height: calc(100vh - 300px);
        border: 1px solid #cfcfcf;
        padding: 6px;
        background: #fff;
        display: flex;
        align-items: center;
        justify-content: center;
      }
      .reg-plot-wrap .shiny-plot-output {
        width: 100%;
        height: 100%;
      }
      .reg-plot-wrap .shiny-plot-output img {
        width: 100%;
        height: 100%;
        object-fit: contain;
      }
    """),

    ui.h2("Mortality overview by region and country"),

    ui.navset_tab(
        # -----------------
        # TAB 1: Dashboard
        # -----------------
        ui.nav_panel(
            "Dashboard",
            ui.tags.div(
                {"class": "grid"},

                ui.tags.div(
                    {"class": "cell"},
                    ui.tags.div({"class": "header"}, "Global value"),
                    ui.tags.div({"class": "kpi-wrap"}, ui.output_text("global_value")),
                ),

                ui.tags.div(
                    {"class": "cell"},
                    ui.tags.div({"class": "header"}, "Regional values"),
                    ui.output_plot("region_bar"),
                ),

                ui.tags.div(
                    {"class": "cell"},
                    ui.tags.div({"class": "header"}, "Filters"),
                    ui.tags.div(
                        {"class": "left-pad"},
                        ui.input_radio_buttons(
                            "region_select",
                            label="Select region",
                            choices=regions,
                            selected=regions[0] if regions else None,
                        ),
                        ui.tags.hr(),
                        ui.input_select(
                            "metric_select",
                            "Variable:",
                            choices=metric_choices,
                            selected="premature_deaths",
                        ),
                        ui.input_select(
                            "year_select",
                            "Year:",
                            choices=[str(y) for y in YEARS],
                            selected=str(LATEST_YEAR),
                        ),

                        # Download buttons for dashboard
                        ui.tags.div(
                            {"class": "dl-row"},
                            ui.download_button("dl_scatter_csv", "Download filtered data (CSV)"),
                            ui.download_button("dl_scatter_png", "Download scatter plot (PNG)"),
                        ),

                        ui.tags.div(
                            {"class": "small"},
                            "Dashboard: bar uses Both sexes; scatter uses all sexes."
                        ),
                    ),
                ),

                ui.tags.div(
                    {"class": "cell"},
                    ui.tags.div({"class": "header"}, "Distribution by country"),
                    ui.output_plot("country_scatter"),
                ),
            )
        ),

        # -----------------
        # TAB 2: World map
        # -----------------
        ui.nav_panel(
            "World map",
            ui.tags.div(
                {"class": "left-pad"},
                ui.tags.div(
                    {"class": "map-controls"},
                    ui.input_select(
                        "map_metric",
                        "Variable:",
                        choices=metric_choices,
                        selected="premature_deaths",
                    ),
                    ui.input_select(
                        "map_year",
                        "Year:",
                        choices=[str(y) for y in YEARS],
                        selected=str(LATEST_YEAR),
                    ),
                    ui.download_button("dl_map_csv", "Download map data (CSV)"),
                ),
                ui.tags.div(
                    {"class": "small"},
                    "Map shows Both sexes only. Values are grouped into ~5 bands (rounded to multiples of 10)."
                ),
                ui.tags.div({"class": "map-wrap"}, ui.output_ui("world_map"))
            )
        ),

        # -----------------
        # TAB 3: Regression
        # -----------------
        ui.nav_panel(
            "Regression",
            ui.tags.div(
                {"class": "left-pad"},

                # Order: Variable, Region, Country, Sex
                ui.tags.div(
                    {"class": "reg-controls"},
                    ui.input_select(
                        "reg_metric",
                        "Variable:",
                        choices=metric_choices,
                        selected="suicides",
                    ),
                    ui.input_select(
                        "reg_region",
                        "Region:",
                        choices=["All"] + regions,
                        selected="All",
                    ),

                    # Country dropdown becomes dynamic
                    ui.output_ui("reg_country_ui"),

                    ui.input_select(
                        "reg_sex",
                        "Sex:",
                        choices=sex_choices,
                        selected="Both sexes",
                    ),
                ),

                ui.tags.div(
                    {"class": "dl-row"},
                    ui.download_button("dl_reg_csv", "Download regression data (CSV)"),
                    ui.download_button("dl_reg_png", "Download regression plot (PNG)"),
                ),

                ui.tags.div(
                    {"class": "small"},
                    "Regression: X = year, Y = selected variable. Margins show histograms."
                ),
                ui.tags.div({"class": "reg-plot-wrap"}, ui.output_plot("reg_joint"))
            )
        ),
    )
)

# -------------------------
# Server
# -------------------------
def server(input, output, session):

    # ---------- Dashboard (Tab 1) ----------
    @reactive.calc
    def metric():
        return input.metric_select()

    @reactive.calc
    def year():
        return int(input.year_select())

    @reactive.calc
    def df_year():
        return mortality[mortality["year"].astype(int) == year()].copy()

    @reactive.calc
    def region_means():
        m = metric()
        df = df_year()
        df = df[df["sex"].eq("Both sexes")].copy()
        df = df.dropna(subset=[m])

        return (
            df.groupby("region", as_index=False)[m]
            .mean()
            .sort_values(m, ascending=False)
        )

    @reactive.calc
    def scatter_df():
        m = metric()
        df = df_year().copy()

        if input.region_select():
            df = df[df["region"] == input.region_select()].copy()

        both = df[df["sex"].eq("Both sexes")].copy().dropna(subset=[m])
        order = (
            both.groupby("country")[m]
            .mean()
            .sort_values(ascending=False)
            .index.tolist()
        )

        df = df[df["country"].isin(order)].copy()
        df = df.dropna(subset=[m])
        df["country"] = pd.Categorical(df["country"], categories=order, ordered=True)
        return df

    @output
    @render.text
    def global_value():
        rm = region_means()
        m = metric()
        if rm.empty:
            return "—"
        return f"{rm[m].mean():.1f}"

    @output
    @render.plot
    def region_bar():
        rm = region_means()
        m = metric()

        fig, ax = plt.subplots(figsize=(10, 5))
        if rm.empty:
            ax.text(0.5, 0.5, "No data", ha="center", va="center")
            ax.axis("off")
            return fig

        sns.barplot(data=rm, y="region", x=m, color="#9e9e9e", ax=ax)

        for bar in ax.patches:
            bar.set_height(0.6)

        for i, row in enumerate(rm.itertuples(index=False)):
            ax.text(getattr(row, m), i, f" {getattr(row, m):.1f}", va="center", fontsize=9)

        ax.tick_params(axis="y", labelsize=9)
        ax.tick_params(axis="x", labelsize=9)
        ax.set_xlabel("")
        ax.set_ylabel("")
        ax.grid(axis="x", alpha=0.25)

        fig.tight_layout()
        return fig

    @output
    @render.plot
    def country_scatter():
        df = scatter_df()
        m = metric()

        fig, ax = plt.subplots(figsize=(18, 6.5))
        if df.empty:
            ax.text(0.5, 0.5, "No data for selected filters", ha="center", va="center")
            ax.axis("off")
            return fig

        sns.scatterplot(
            data=df,
            x="country",
            y=m,
            hue="sex",
            s=80,
            alpha=0.9,
            ax=ax
        )

        ax.tick_params(axis="x", rotation=90, labelsize=7)
        ax.tick_params(axis="y", labelsize=9)
        ax.legend(title="", loc="upper center", ncol=3, frameon=False, fontsize=9)
        ax.grid(axis="y", alpha=0.2)
        ax.set_xlabel("")
        ax.set_ylabel("")

        fig.tight_layout()
        return fig

    # ---------- Downloads: Dashboard ----------
    @output
    @render.download(filename=lambda: f"dashboard_filtered_{input.metric_select()}_{input.year_select()}.csv")
    def dl_scatter_csv():
        df = scatter_df().copy()
        m = input.metric_select()
        keep = [c for c in ["year", "region", "country", "sex", m] if c in df.columns]
        yield df[keep].to_csv(index=False)

    @output
    @render.download(filename=lambda: f"scatter_{input.metric_select()}_{input.year_select()}.png")
    def dl_scatter_png():
        df = scatter_df()
        m = input.metric_select()

        fig, ax = plt.subplots(figsize=(18, 6.5))
        if df.empty:
            ax.text(0.5, 0.5, "No data for selected filters", ha="center", va="center")
            ax.axis("off")
        else:
            sns.scatterplot(data=df, x="country", y=m, hue="sex", s=80, alpha=0.9, ax=ax)
            ax.tick_params(axis="x", rotation=90, labelsize=7)
            ax.tick_params(axis="y", labelsize=9)
            ax.legend(title="", loc="upper center", ncol=3, frameon=False, fontsize=9)
            ax.grid(axis="y", alpha=0.2)
            ax.set_xlabel("")
            ax.set_ylabel("")
        fig.tight_layout()

        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=200, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        yield buf.getvalue()

    # ---------- Map (Tab 2) ----------
    def make_bins_rounded_to_10(values: pd.Series, target_bins: int = 5):
        vals = values.dropna()
        if vals.empty:
            return [0, 10], ["No data"]

        vmin = float(vals.min())
        vmax = float(vals.max())

        vmin10 = math.floor(vmin / 10.0) * 10
        vmax10 = math.ceil(vmax / 10.0) * 10
        span = max(10.0, vmax10 - vmin10)

        raw_width = span / target_bins
        bin_width = max(10, int(math.ceil(raw_width / 10.0) * 10))

        edges = list(range(int(vmin10), int(vmax10) + bin_width, bin_width))
        if len(edges) < 3:
            edges = [int(vmin10), int(vmax10) + bin_width]

        labels = [f"{edges[i]}–{edges[i+1]}" for i in range(len(edges) - 1)]
        return edges, labels

    @reactive.calc
    def map_metric():
        return input.map_metric()

    @reactive.calc
    def map_year():
        return int(input.map_year())

    @reactive.calc
    def map_df():
        m = map_metric()

        df = mortality[
            (mortality["year"].astype(int) == map_year())
            & (mortality["sex"] == "Both sexes")
        ].copy()

        df = df.dropna(subset=[m])
        df = df.groupby("country", as_index=False)[m].mean()

        edges, labels = make_bins_rounded_to_10(df[m], target_bins=5)
        df["bin"] = pd.cut(df[m], bins=edges, labels=labels, include_lowest=True, right=False)
        df["bin"] = pd.Categorical(df["bin"], categories=labels, ordered=True)
        return df, labels

    @output
    @render.ui
    def world_map():
        df, labels = map_df()
        m = map_metric()
        label = metric_choices.get(m, m)

        if df.empty:
            return ui.tags.div("No data for selected year/variable.")

        fig = px.choropleth(
            df,
            locations="country",
            locationmode="country names",
            color="bin",
            category_orders={"bin": labels},
            hover_name="country",
            hover_data={m: True, "bin": True},
            title=f"{label} (Both sexes) — {map_year()}",
        )

        fig.update_layout(
            autosize=True,
            height=800,
            margin=dict(l=0, r=0, t=50, b=0),
            legend_title_text="Value band",
        )

        html = fig.to_html(full_html=False, include_plotlyjs="cdn")
        return ui.tags.iframe(srcdoc=html)

    # ---------- Download: Map data ----------
    @output
    @render.download(filename=lambda: f"map_data_{input.map_metric()}_{input.map_year()}.csv")
    def dl_map_csv():
        df, _labels = map_df()
        m = input.map_metric()
        out = df[["country", m, "bin"]].copy()
        yield out.to_csv(index=False)

    # ---------- Regression (Tab 3) ----------
    @reactive.calc
    def reg_countries():
        """Countries available for the selected regression region."""
        if input.reg_region() == "All":
            return all_countries
        return sorted(
            mortality.loc[mortality["region"] == input.reg_region(), "country"]
            .dropna()
            .unique()
            .tolist()
        )

    @output
    @render.ui
    def reg_country_ui():
        choices = ["All"] + reg_countries()
        # Preserve current selection if still valid, else reset to "All"
        current = input.reg_country() if "reg_country" in input else "All"
        selected = current if current in choices else "All"

        return ui.input_select(
            "reg_country",
            "Country:",
            choices=choices,
            selected=selected,
        )

    @reactive.calc
    def reg_df():
        df = mortality.copy()

        # Sex filter
        df = df[df["sex"].eq(input.reg_sex())].copy()

        # Region filter
        if input.reg_region() != "All":
            df = df[df["region"] == input.reg_region()].copy()

        # Country filter
        if input.reg_country() != "All":
            df = df[df["country"] == input.reg_country()].copy()

        m = input.reg_metric()
        df = df[["year", m, "region", "country", "sex"]].dropna(subset=["year", m])
        return df

    @output
    @render.plot
    def reg_joint():
        df = reg_df()
        m = input.reg_metric()
        y_label = metric_choices.get(m, m)

        if df.empty or df["year"].nunique() < 2:
            fig, ax = plt.subplots(figsize=(8, 4))
            ax.text(0.5, 0.5, "Not enough data for regression (need at least 2 years).",
                    ha="center", va="center")
            ax.axis("off")
            return fig

        g = sns.JointGrid(data=df, x="year", y=m, height=7, ratio=4, space=0.2)
        g.plot(sns.regplot, sns.histplot)

        g.ax_joint.set_xlabel("Year")
        g.ax_joint.set_ylabel(y_label)

        g.fig.set_size_inches(12, 6.5)
        g.fig.subplots_adjust(left=0.07, right=0.98, top=0.90, bottom=0.10)

        sex_title = input.reg_sex()
        g.fig.suptitle(
            f"Linear regression: {y_label} vs Year ({sex_title}) — Region: {input.reg_region()}, Country: {input.reg_country()}",
            y=0.98,
            fontsize=12,
            fontweight="bold",
        )

        return g.fig

    # ---------- Downloads: Regression ----------
    @output
    @render.download(filename=lambda: f"regression_data_{input.reg_metric()}_{input.reg_region()}_{input.reg_country()}_{input.reg_sex()}.csv")
    def dl_reg_csv():
        df = reg_df().copy()
        yield df.to_csv(index=False)

    @output
    @render.download(filename=lambda: f"regression_plot_{input.reg_metric()}_{input.reg_region()}_{input.reg_country()}_{input.reg_sex()}.png")
    def dl_reg_png():
        df = reg_df()
        m = input.reg_metric()
        y_label = metric_choices.get(m, m)

        if df.empty or df["year"].nunique() < 2:
            fig, ax = plt.subplots(figsize=(8, 4))
            ax.text(0.5, 0.5, "Not enough data for regression (need at least 2 years).",
                    ha="center", va="center")
            ax.axis("off")
        else:
            g = sns.JointGrid(data=df, x="year", y=m, height=7, ratio=4, space=0.2)
            g.plot(sns.regplot, sns.histplot)

            g.ax_joint.set_xlabel("Year")
            g.ax_joint.set_ylabel(y_label)

            g.fig.set_size_inches(12, 6.5)
            g.fig.subplots_adjust(left=0.07, right=0.98, top=0.90, bottom=0.10)

            sex_title = input.reg_sex()
            g.fig.suptitle(
                f"Linear regression: {y_label} vs Year ({sex_title}) — Region: {input.reg_region()}, Country: {input.reg_country()}",
                y=0.98,
                fontsize=12,
                fontweight="bold",
            )

            fig = g.fig

        buf = io.BytesIO()
        fig.savefig(buf, format="png", dpi=200, bbox_inches="tight")
        plt.close(fig)
        buf.seek(0)
        yield buf.getvalue()


app = App(app_ui, server)