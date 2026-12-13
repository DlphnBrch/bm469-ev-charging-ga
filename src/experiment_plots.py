"""Deney kayıtlarından karşılaştırma ve yakınsama grafikleri üretir."""

from pathlib import Path
import math

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter, MaxNLocator

NAVY = "#153451"
TEAL = "#007E76"
ORANGE = "#C04C23"
PURPLE = "#6554AF"
MUTED = "#4C6175"
GRID = "#DDE6EC"


def number(value, digits=2):
    return f"{value:.{digits}f}".replace(".", ",")


def label(name, row):
    if name == "base":
        return "Varsayılan"
    if name.startswith("pop"):
        return f"Popülasyon  {int(row.population)}"
    if name.startswith("mut"):
        return f"Mutasyon  %{row.mutation * 100:.0f}"
    return f"Çaprazlama  %{row.crossover * 100:.0f}"


def header(fig, title, subtitle):
    fig.text(0.043, 0.935, title, size=20, weight="bold", color=NAVY)
    fig.text(0.044, 0.882, subtitle, size=11, color=MUTED)


def save(fig, output, name, note):
    fig.text(0.044, 0.041, note, size=10, color=MUTED)
    fig.savefig(output / name, dpi=145, facecolor="white")
    plt.close(fig)


def comparison_plot(data, labels, colors, output, *, sizes=False):
    fig, axes = plt.subplots(1, 3, figsize=(13.2, 5 if sizes else 7.3))
    fig.subplots_adjust(left=0.225, right=0.969, top=0.735 if sizes else 0.78,
                        bottom=0.18 if sizes else 0.137, wspace=0.22)
    count = int(data["runs"].iloc[0])
    fields = [
        ("bound_hits", "Alt sınıra ulaşan koşu", lambda v: f"{int(v)}/{count}"),
        ("mean_gap_pct", "Alt sınırın üzerindeki maliyet", lambda v: "%" + number(v, 3)),
        ("mean_cpu_s", "Ortalama işlemci süresi", lambda v: number(v) + " sn"),
    ]
    for ax, (column, title, formatter) in zip(axes, fields):
        ax.set_title(title, fontsize=11, weight="bold", color=NAVY, pad=13)
        maximum = count if column == "bound_hits" else data[column].max()
        if not math.isfinite(maximum) or maximum <= 0:
            maximum = 1
        ax.set_xlim(0, maximum * 1.45)
        ax.set_ylim(len(data) - 0.46, -0.54)
        ax.axis("off")
        for i, (value, color) in enumerate(zip(data[column], colors)):
            ax.axhline(i + 0.5, color=GRID, lw=0.7, zorder=0)
            if ax is axes[0]:
                ax.text(-0.055 * maximum, i, labels[i], ha="right", va="center",
                        fontsize=11, color=color, weight="bold")
            if math.isfinite(value):
                ax.barh(i, value, color=color, height=0.45 if sizes else 0.5)
                ax.text(value + 0.04 * maximum, i, formatter(value), va="center",
                        fontsize=10, color=NAVY)
            else:
                ax.text(0, i, "Geçerli plan yok", va="center", color=MUTED)
    if sizes:
        header(fig, "Oturum sayısı ve şarj yükü",
               f"İlk kayıttan başlayan iç içe üç grup   /   Her grupta {count} koşu   /   Varsayılan GA ayarları")
        save(fig, output, "problem_size.png",
             "Her grup kendi alt sınırıyla karşılaştırılır. Tüm araçların en ucuz saatlerini aynı anda kullanmak mümkün olmayabilir.")
    else:
        base = data.loc["base"]
        header(fig, "GA parametrelerinin maliyete ve süreye etkisi",
               f"{int(base.sessions)} oturum   /   {int(base.generations)} nesil   /   Her ayarda aynı {count} tohum"
               f"   /   Referans ayarda {int(base.population)} birey, %{base.mutation * 100:.0f} mutasyon, %{base.crossover * 100:.0f} çaprazlama")
        save(fig, output, "parameters.png",
             "Her satırda tek ayar değişir. Maliyet farkı geçerli planların ortalamasına, işlemci süresi tüm koşulara dayanır.")


def convergence_plot(data, history, output):
    fig, axes = plt.subplots(2, 2, figsize=(13.2, 8.4))
    fig.subplots_adjust(left=0.078, right=0.967, top=0.79, bottom=0.14, wspace=0.19, hspace=0.51)
    base = data.loc["base"]
    header(fig, "Nesiller ilerledikçe maliyet nasıl değişiyor?",
           f"{int(base.sessions)} oturum   /   {int(base.runs)} tohum   /   Alt sınır {number(base.lower_bound, 5)} maliyet birimi")
    panels = [
        ("Popülasyon büyüklüğü", "population", ("base", "pop40", "pop120")),
        ("Gen başına mutasyon olasılığı", "mutation", ("base", "mut0", "mut10", "mut40")),
        ("Çaprazlama olasılığı", "crossover", ("base", "cross0", "cross65", "cross100")),
    ]
    trace = history.copy()
    trace.loc[~trace["valid"], "cost"] = float("nan")
    curves = trace.groupby(["case", "generation"])["cost"].mean().unstack(0)
    gap = 100 * (curves - base.lower_bound) / base.lower_bound
    for ax, (title, field, names) in zip(axes.flat, panels):
        ax.set_title(title, loc="left", weight="bold", fontsize=12, color=NAVY, pad=10)
        for name, color in zip(names, [NAVY, ORANGE, TEAL, PURPLE]):
            setting = data.loc[name, field]
            value = f"{int(setting)} birey" if field == "population" else f"%{setting * 100:.0f}"
            ax.plot(gap.index, gap[name], lw=2, label=value, color=color)
        ax.yaxis.set_major_formatter(FuncFormatter(lambda v, _: "%" + number(v, 1)))
        ax.set_ylim(bottom=0)
        ax.legend(loc="upper right", ncol=2, fontsize=9, frameon=False)
    ax = axes[1, 1]
    hits = history[history["case"] == "base"].groupby("generation")["bound_hit"].sum()
    ax.set_title("Varsayılan ayarda alt sınıra ulaşan koşu sayısı", loc="left",
                 weight="bold", fontsize=12, color=NAVY, pad=10)
    ax.fill_between(hits.index, hits.to_numpy(), step="post", color="#C5E7E2")
    ax.step(hits.index, hits.to_numpy(), where="post", color=TEAL, lw=2.5)
    ax.set_ylim(0, int(base.runs) + 0.35)
    ax.yaxis.set_major_locator(MaxNLocator(nbins=6, integer=True))
    for ax in axes.flat:
        ax.set_xlim(0, int(base.generations))
        ax.xaxis.set_major_locator(MaxNLocator(nbins=7, integer=True))
        ax.set_xlabel("Nesil", fontsize=10, color=MUTED)
        ax.tick_params(colors=MUTED, length=0, labelsize=9, pad=6)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for spine in ax.spines.values():
            spine.set_visible(False)
    save(fig, output, "convergence.png",
         "İlk üç grafik geçerli planların ortalama maliyetinin alt sınırı ne kadar aştığını gösterir. Nesil 0 başlangıç popülasyonudur.")


def draw_experiments(summary, history, output: Path):
    params = summary.drop(index=["small", "large"])
    labels = [label(name, row) for name, row in params.iterrows()]
    colors = [NAVY if name == "base" else ORANGE if name in ("mut0", "cross0") else TEAL
              for name in params.index]
    comparison_plot(params, labels, colors, output)
    sizes = summary.loc[["small", "base", "large"]]
    labels = [f"{int(row.sessions)} oturum\n{number(row.target_kwh, 3)} kWh" for row in sizes.itertuples()]
    comparison_plot(sizes, labels, [TEAL, NAVY, PURPLE], output, sizes=True)
    convergence_plot(summary, history, output)
