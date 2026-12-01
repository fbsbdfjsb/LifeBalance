from dataclasses import dataclass
from html import escape
from statistics import mean

from .health import METRICS


def number(value):
    return f"{value:,}".replace(",", " ").replace(".", ",")


def formatted(kind, value):
    if kind == "sleep":
        hours, minutes = divmod(round(value), 60)
        return f"{hours} ч {minutes:02d} мин" if minutes else f"{hours} ч"
    if kind in ("energy", "mood"):
        return f"{value:.1f}".rstrip("0").rstrip(".").replace(".", ",") + " из 10"
    return f"{number(round(value))} {METRICS[kind][1]}"


@dataclass(frozen=True)
class MetricSummary:
    key: str
    count: int
    average: float | None
    previous_count: int
    previous_average: float | None
    hits: int | None

    @property
    def title(self):
        return METRICS[self.key][0]

    @property
    def value(self):
        return self.format(self.average)

    @property
    def previous(self):
        return self.format(self.previous_average)

    def format(self, value):
        return formatted(self.key, value) if value is not None else "—"

    @property
    def change(self):
        if self.average is None or self.previous_average is None:
            return "—"
        delta = self.average - self.previous_average
        value = self.format(abs(delta))
        return f"{'+' if delta >= 0 else '−'}{value}" if value != self.format(0) else "Без изменений"


def summarize(series, baseline, goals):
    summaries = {}
    for key in METRICS:
        now, previous = ([day[key] for day in period.values() if key in day]
                         for period in (series, baseline))
        summaries[key] = MetricSummary(
            key, len(now), mean(now) if now else None, len(previous),
            mean(previous) if previous else None,
            sum(value >= goals[key] for value in now) if key in ("steps", "sleep") else None,
        )
    return summaries


def feedback(summaries, trainings, training_goal, period_days):
    steps, sleep = (summaries[key] for key in ("steps", "sleep"))
    if trainings >= training_goal:
        return ("Цель по тренировкам выполнена!",
                f"За последние 7 дней вы записали {trainings} тренировок при цели {training_goal}. "
                "Если расписание было удобным, его можно повторить на следующей неделе.")
    checks = [item for item in (steps, sleep) if item.count]
    if checks and all(item.count >= 3 and item.hits == item.count for item in checks):
        results = " · ".join(f"{item.title}: {item.hits} из {item.count}" for item in checks)
        return ("Отличный результат по личным целям",
                f"Во все дни с отметками по этим показателям цели достигнуты. {results}.")
    if steps.count >= 3 and steps.hits * 2 < steps.count:
        return ("Попробуйте прогулку в удобное время",
                f"Цель по шагам отмечена в {steps.hits} из {steps.count} дней с данными. "
                "Выберите один день и добавьте короткую прогулку к привычному маршруту.")
    if sleep.count >= 3 and sleep.hits * 2 < sleep.count:
        return ("Посмотрите на расписание сна",
                f"Цель по сну отмечена в {sleep.hits} из {sleep.count} дней с данными. "
                "Попробуйте выбрать удобное время для подготовки ко сну в настройках.")
    if max(steps.count, sleep.count) < min(3, period_days):
        return ("Добавьте несколько отметок",
                "С отметками шагов или сна за несколько дней будет проще оценить свой ритм.")
    return ("Наметьте следующий шаг",
            f"За последние 7 дней записано тренировок: {trainings} из {training_goal}. "
            "Если неделя занята, выберите удобный день для следующей тренировки.")


def report_html(period, baseline_period, coverage, demo, cards, insight, summaries, findings,
                metric_title, chart_base64, chart_note):
    def day_range(dates):
        return f"{dates[0]:%d.%m.%Y} — {dates[1]:%d.%m.%Y}"

    card_content = "".join(
        f'<article><span>{escape(title)}</span><strong>{escape(value)}</strong>'
        f'<small>{escape(detail)}</small></article>' for title, value, detail in cards
    )
    rows = "".join(
        '<tr>' + "".join(f'<td>{escape(text)}</td>' for text in (
            item.title, f"{item.value} ({item.count} дн.)" if item.count else "—",
            f"{item.previous} ({item.previous_count} дн.)" if item.previous_count else "—", item.change,
        )) + '</tr>' for item in summaries.values()
    )
    chart = (f'<img alt="{escape(metric_title)}" src="data:image/png;base64,{chart_base64}">'
             if chart_base64 else '<p>За выбранный период по этому показателю записей нет.</p>')
    notes = "".join(f"<li>{escape(note)}</li>" for note in findings)
    mode = "Демонстрационный режим · синтетические данные" if demo else "Личный отчёт"
    return f"""<!doctype html>
<html lang="ru"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>LifeBalance · Отчёт за {day_range(period)}</title>
<style>
:root {{color-scheme:light}}
* {{box-sizing:border-box}}
body {{margin:0;background:#eef4f0;color:#233d34;font:16px/1.55 'Segoe UI',system-ui,sans-serif}}
main {{max-width:1050px;margin:auto;padding:32px}}
header {{background:#1a483d;color:#fff;border-radius:24px;padding:32px}}
header p {{color:#d0e8db;margin:6px 0}}
h1 {{font-size:clamp(30px,5vw,52px);line-height:1.12;margin:10px 0}}
h2 {{margin:0 0 12px;font-size:23px}}
.cards {{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:16px 0}}
article,section {{background:#fff;border:1px solid #dae8e1;border-radius:18px;padding:18px}}
article strong {{display:block;font-size:30px;line-height:1.2;margin:8px 0;color:#205b46}}
small {{display:block;color:#51695e}}
section {{margin:14px 0}}
.insight {{background:#e2f2e8}}
p {{margin:6px 0}}
img {{display:block;width:100%;height:auto}}
.table {{overflow-x:auto}}
table {{border-collapse:collapse;width:100%;text-align:left}}
th,td {{padding:9px;border-bottom:1px solid #e4ede8}}
th {{background:#edf5ef}}
li {{margin:8px 0}}
@media print {{body {{background:white}} main {{padding:0}} section,article,header {{break-inside:avoid}}}}
@media(max-width:550px) {{main {{padding:12px}} header {{padding:20px}}}}
</style>
<main>
<header><p>LifeBalance · {mode}</p><h1>Итоги периода</h1><p>{day_range(period)} · {escape(coverage)}</p></header>
<div class="cards">{card_content}</div>
<section class="insight"><h2>{escape(insight[0])}</h2><p>{escape(insight[1])}</p></section>
<section><h2>Динамика · {escape(metric_title)}</h2>{chart}<p>{escape(chart_note)}</p></section>
<section><h2>Сравнение периодов</h2><p>Предыдущий период · {day_range(baseline_period)}</p>
<div class="table"><table><thead><tr><th>Показатель</th><th>Сейчас</th><th>Раньше</th><th>Разница</th></tr></thead>
<tbody>{rows}</tbody></table></div>
<p>Средние рассчитаны по дням с записями. Пропуски не входят в расчёт.</p></section>
<section><h2>Наблюдения</h2><ul>{notes}</ul></section>
</main></html>
"""
