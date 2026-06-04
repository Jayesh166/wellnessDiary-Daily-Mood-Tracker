#!/usr/bin/env python3
"""
WellnessDiary — Daily Mood, Sleep, and Energy Logger
Single-file Tkinter + SQLite + Matplotlib application.

Features:
 - Local SQLite DB (wellness.db) with auto-creation
 - Daily entry form: date, mood, sleep hours, energy (1-10), notes
 - CRUD: Add, Edit (select & load), Delete entries
 - Search / filter by date range
 - Export / Import CSV
 - Charts: Mood trend, Weekly averages, Sleep vs Energy scatter
 - Summary stats: averages and counts
 - Data stored in ~/.wellness_diary/ (or current dir fallback)
"""

import os
import sqlite3
from datetime import datetime, date, timedelta
import csv
import statistics
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import matplotlib
# Use TkAgg backend for embedding
matplotlib.use("TkAgg")
from matplotlib.figure import Figure
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import pandas as pd

# -----------------------
# Paths & DB initialization
# -----------------------
APP_DIR = os.path.join(os.path.expanduser("~"), ".wellness_diary")
DB_PATH = os.path.join(APP_DIR, "wellness.db")
os.makedirs(APP_DIR, exist_ok=True)

def get_conn():
    return sqlite3.connect(DB_PATH)

def init_db():
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
    CREATE TABLE IF NOT EXISTS entries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        entry_date TEXT NOT NULL,
        mood TEXT NOT NULL,
        mood_score INTEGER NOT NULL,
        sleep_hours REAL NOT NULL,
        energy INTEGER NOT NULL,
        notes TEXT,
        created_at TEXT NOT NULL
    )
    """)
    conn.commit()
    conn.close()

init_db()

# -----------------------
# Database utilities
# -----------------------
def insert_entry(entry_date, mood, mood_score, sleep_hours, energy, notes):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
    INSERT INTO entries (entry_date, mood, mood_score, sleep_hours, energy, notes, created_at)
    VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (entry_date, mood, mood_score, sleep_hours, energy, notes, datetime.now().isoformat()))
    conn.commit()
    conn.close()

def update_entry(entry_id, entry_date, mood, mood_score, sleep_hours, energy, notes):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("""
    UPDATE entries SET entry_date=?, mood=?, mood_score=?, sleep_hours=?, energy=?, notes=?
    WHERE id=?
    """, (entry_date, mood, mood_score, sleep_hours, energy, notes, entry_id))
    conn.commit()
    conn.close()

def delete_entry(entry_id):
    conn = get_conn()
    cur = conn.cursor()
    cur.execute("DELETE FROM entries WHERE id=?", (entry_id,))
    conn.commit()
    conn.close()

def fetch_entries(start_date=None, end_date=None):
    conn = get_conn()
    cur = conn.cursor()
    if start_date and end_date:
        cur.execute("SELECT * FROM entries WHERE entry_date BETWEEN ? AND ? ORDER BY entry_date ASC", (start_date, end_date))
    else:
        cur.execute("SELECT * FROM entries ORDER BY entry_date ASC")
    rows = cur.fetchall()
    conn.close()
    # map to dicts
    keys = ["id", "entry_date", "mood", "mood_score", "sleep_hours", "energy", "notes", "created_at"]
    return [dict(zip(keys, r)) for r in rows]

def fetch_last_n_days(n=30):
    today = date.today()
    start = (today - timedelta(days=n-1)).isoformat()
    return fetch_entries(start, today.isoformat())

# -----------------------
# Helper functions
# -----------------------
MOOD_CHOICES = [
    ("Very Happy", 5),
    ("Happy", 4),
    ("Neutral", 3),
    ("Sad", 2),
    ("Very Sad", 1),
    ("Anxious", 2),
    ("Relaxed", 4)
]

def mood_to_score(mood_text):
    for m,s in MOOD_CHOICES:
        if m == mood_text:
            return s
    # fallback: neutral
    return 3

def parse_date(s):
    try:
        return datetime.strptime(s, "%Y-%m-%d").date()
    except Exception:
        return None

# -----------------------
# GUI Application
# -----------------------
class WellnessApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("WellnessDiary — Mood, Sleep & Energy Logger")
        self.geometry("1000x700")
        self.resizable(True, True)
        self.selected_entry_id = None

        self.create_widgets()
        self.refresh_table()
        self.draw_mood_trend()  # initial chart

    def create_widgets(self):
        # Top frame: entry form
        top = ttk.LabelFrame(self, text="Daily Entry")
        top.pack(side=tk.TOP, fill=tk.X, padx=8, pady=6)

        # Date
        ttk.Label(top, text="Date (YYYY-MM-DD):").grid(row=0, column=0, sticky=tk.W, padx=4, pady=4)
        self.date_var = tk.StringVar(value=date.today().isoformat())
        ttk.Entry(top, textvariable=self.date_var, width=14).grid(row=0, column=1, padx=4, pady=4)

        # Mood
        ttk.Label(top, text="Mood:").grid(row=0, column=2, sticky=tk.W, padx=4, pady=4)
        self.mood_var = tk.StringVar(value=MOOD_CHOICES[1][0])
        mood_names = [m for m,_ in MOOD_CHOICES]
        ttk.Combobox(top, textvariable=self.mood_var, values=mood_names, width=18).grid(row=0, column=3, padx=4, pady=4)

        # Sleep
        ttk.Label(top, text="Sleep Hours:").grid(row=1, column=0, sticky=tk.W, padx=4, pady=4)
        self.sleep_var = tk.StringVar(value="7.5")
        ttk.Entry(top, textvariable=self.sleep_var, width=8).grid(row=1, column=1, padx=4, pady=4)

        # Energy
        ttk.Label(top, text="Energy (1-10):").grid(row=1, column=2, sticky=tk.W, padx=4, pady=4)
        self.energy_var = tk.IntVar(value=7)
        ttk.Scale(top, from_=1, to=10, orient=tk.HORIZONTAL, variable=self.energy_var, length=140).grid(row=1, column=3, padx=4, pady=4)
        self.energy_label = ttk.Label(top, textvariable=self.energy_var)
        self.energy_label.grid(row=1, column=4, padx=6)

        # Notes
        ttk.Label(top, text="Notes (optional):").grid(row=2, column=0, sticky=tk.NW, padx=4, pady=4)
        self.notes_text = tk.Text(top, height=3, width=60)
        self.notes_text.grid(row=2, column=1, columnspan=4, padx=4, pady=4)

        # Buttons
        btn_frame = ttk.Frame(top)
        btn_frame.grid(row=3, column=0, columnspan=5, pady=6)
        ttk.Button(btn_frame, text="Save Entry", command=self.save_entry).pack(side=tk.LEFT, padx=6)
        ttk.Button(btn_frame, text="Update Selected", command=self.update_selected).pack(side=tk.LEFT, padx=6)
        ttk.Button(btn_frame, text="Delete Selected", command=self.delete_selected).pack(side=tk.LEFT, padx=6)
        ttk.Button(btn_frame, text="Clear Form", command=self.clear_form).pack(side=tk.LEFT, padx=6)
        ttk.Button(btn_frame, text="Export CSV", command=self.export_csv).pack(side=tk.LEFT, padx=6)
        ttk.Button(btn_frame, text="Import CSV", command=self.import_csv).pack(side=tk.LEFT, padx=6)

        # Middle: Table and filters
        mid = ttk.Frame(self)
        mid.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=8, pady=6)

        # Filters
        filter_frame = ttk.LabelFrame(mid, text="Filters")
        filter_frame.pack(side=tk.TOP, fill=tk.X, padx=4, pady=4)
        ttk.Label(filter_frame, text="Start Date:").grid(row=0, column=0, padx=4, pady=2)
        self.filter_start = tk.StringVar(value=(date.today() - timedelta(days=30)).isoformat())
        ttk.Entry(filter_frame, textvariable=self.filter_start, width=12).grid(row=0, column=1, padx=4)
        ttk.Label(filter_frame, text="End Date:").grid(row=0, column=2, padx=4)
        self.filter_end = tk.StringVar(value=date.today().isoformat())
        ttk.Entry(filter_frame, textvariable=self.filter_end, width=12).grid(row=0, column=3, padx=4)
        ttk.Button(filter_frame, text="Apply", command=self.refresh_table).grid(row=0, column=4, padx=6)
        ttk.Button(filter_frame, text="Last 7 days", command=lambda: self.quick_filter(7)).grid(row=0, column=5, padx=4)
        ttk.Button(filter_frame, text="Last 30 days", command=lambda: self.quick_filter(30)).grid(row=0, column=6, padx=4)
        ttk.Button(filter_frame, text="All", command=self.show_all).grid(row=0, column=7, padx=4)

        # Table for entries
        table_frame = ttk.Frame(mid)
        table_frame.pack(side=tk.TOP, fill=tk.BOTH, expand=True)
        cols = ("id", "entry_date", "mood", "mood_score", "sleep_hours", "energy", "notes", "created_at")
        self.tree = ttk.Treeview(table_frame, columns=cols, show="headings", height=10)
        headings = {
            "id":"ID","entry_date":"Date","mood":"Mood","mood_score":"MoodScore",
            "sleep_hours":"Sleep(hours)","energy":"Energy","notes":"Notes","created_at":"CreatedAt"
        }
        for c in cols:
            self.tree.heading(c, text=headings[c])
            self.tree.column(c, width=110 if c!="notes" else 250, anchor=tk.CENTER)
        vsb = ttk.Scrollbar(table_frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscroll=vsb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.bind("<<TreeviewSelect>>", self.on_select)

        # Right: Charts & summary
        right = ttk.LabelFrame(self, text="Analytics & Charts")
        right.pack(side=tk.TOP, fill=tk.BOTH, expand=True, padx=8, pady=6)

        # Chart container
        self.chart_container = ttk.Frame(right)
        self.chart_container.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        # Summary stats
        stats_frame = ttk.Frame(right)
        stats_frame.pack(side=tk.RIGHT, fill=tk.Y, padx=8)
        ttk.Label(stats_frame, text="Summary (current filter)", font=("Arial", 11, "bold")).pack(anchor=tk.NW, pady=6)
        self.stat_mood = ttk.Label(stats_frame, text="Avg Mood Score: —")
        self.stat_mood.pack(anchor=tk.NW, pady=4)
        self.stat_sleep = ttk.Label(stats_frame, text="Avg Sleep (hrs): —")
        self.stat_sleep.pack(anchor=tk.NW, pady=4)
        self.stat_energy = ttk.Label(stats_frame, text="Avg Energy: —")
        self.stat_energy.pack(anchor=tk.NW, pady=4)
        ttk.Button(stats_frame, text="Mood Trend", command=self.draw_mood_trend).pack(fill=tk.X, pady=6)
        ttk.Button(stats_frame, text="Weekly Averages", command=self.draw_weekly_averages).pack(fill=tk.X, pady=6)
        ttk.Button(stats_frame, text="Sleep vs Energy", command=self.draw_sleep_energy).pack(fill=tk.X, pady=6)

    # -----------------------
    # Form actions
    # -----------------------
    def save_entry(self):
        d = self.date_var.get().strip()
        if not parse_date(d):
            messagebox.showerror("Date error", "Date must be YYYY-MM-DD")
            return
        mood = self.mood_var.get().strip()
        mood_score = mood_to_score(mood)
        try:
            sleep = float(self.sleep_var.get())
        except:
            messagebox.showerror("Input error", "Sleep hours must be numeric (e.g., 7.5)")
            return
        energy = int(self.energy_var.get())
        notes = self.notes_text.get("1.0", "end").strip()
        insert_entry(d, mood, mood_score, sleep, energy, notes)
        messagebox.showinfo("Saved", "Entry saved.")
        self.clear_form()
        self.refresh_table()

    def update_selected(self):
        if self.selected_entry_id is None:
            messagebox.showwarning("Select", "Select an entry in table to update.")
            return
        d = self.date_var.get().strip()
        if not parse_date(d):
            messagebox.showerror("Date error", "Date must be YYYY-MM-DD")
            return
        mood = self.mood_var.get().strip()
        mood_score = mood_to_score(mood)
        try:
            sleep = float(self.sleep_var.get())
        except:
            messagebox.showerror("Input error", "Sleep hours must be numeric (e.g., 7.5)")
            return
        energy = int(self.energy_var.get())
        notes = self.notes_text.get("1.0", "end").strip()
        update_entry(self.selected_entry_id, d, mood, mood_score, sleep, energy, notes)
        messagebox.showinfo("Updated", "Entry updated.")
        self.clear_form()
        self.refresh_table()

    def delete_selected(self):
        if self.selected_entry_id is None:
            messagebox.showwarning("Select", "Select an entry to delete.")
            return
        if messagebox.askyesno("Confirm", "Delete selected entry?"):
            delete_entry(self.selected_entry_id)
            messagebox.showinfo("Deleted", "Entry deleted.")
            self.selected_entry_id = None
            self.clear_form()
            self.refresh_table()

    def clear_form(self):
        self.selected_entry_id = None
        self.date_var.set(date.today().isoformat())
        self.mood_var.set(MOOD_CHOICES[1][0])
        self.sleep_var.set("7.5")
        self.energy_var.set(7)
        self.notes_text.delete("1.0", tk.END)
        # clear tree selection
        for s in self.tree.selection():
            self.tree.selection_remove(s)

    # -----------------------
    # Table & Filters
    # -----------------------
    def refresh_table(self):
        # clear
        for i in self.tree.get_children():
            self.tree.delete(i)
        s = self.filter_start.get().strip()
        e = self.filter_end.get().strip()
        try:
            if s and e:
                # validate dates
                if not parse_date(s) or not parse_date(e):
                    raise ValueError
                rows = fetch_entries(s, e)
            else:
                rows = fetch_entries()
        except Exception:
            messagebox.showerror("Filter error", "Start/End dates must be YYYY-MM-DD or left blank.")
            return
        for r in rows:
            self.tree.insert("", tk.END, values=(
                r["id"], r["entry_date"], r["mood"], r["mood_score"], r["sleep_hours"], r["energy"], r["notes"], r["created_at"]
            ))
        # update stats and chart
        self.update_stats(rows)
        self.draw_mood_trend(rows)

    def quick_filter(self, days):
        end = date.today()
        start = end - timedelta(days=days-1)
        self.filter_start.set(start.isoformat())
        self.filter_end.set(end.isoformat())
        self.refresh_table()

    def show_all(self):
        self.filter_start.set("")
        self.filter_end.set("")
        self.refresh_table()

    def on_select(self, _evt):
        sel = self.tree.selection()
        if not sel:
            return
        vals = self.tree.item(sel[0])["values"]
        self.selected_entry_id = vals[0]
        self.date_var.set(vals[1])
        self.mood_var.set(vals[2])
        self.sleep_var.set(str(vals[4]))
        self.energy_var.set(int(vals[5]))
        # load notes (may be long)
        notes = vals[6] or ""
        self.notes_text.delete("1.0", tk.END)
        self.notes_text.insert(tk.END, notes)

    # -----------------------
    # Stats & Charts
    # -----------------------
    def update_stats(self, rows):
        if not rows:
            self.stat_mood.config(text="Avg Mood Score: —")
            self.stat_sleep.config(text="Avg Sleep (hrs): —")
            self.stat_energy.config(text="Avg Energy: —")
            return
        mood_scores = [r["mood_score"] for r in rows]
        sleeps = [float(r["sleep_hours"]) for r in rows]
        energies = [int(r["energy"]) for r in rows]
        self.stat_mood.config(text=f"Avg Mood Score: {statistics.mean(mood_scores):.2f}")
        self.stat_sleep.config(text=f"Avg Sleep (hrs): {statistics.mean(sleeps):.2f}")
        self.stat_energy.config(text=f"Avg Energy: {statistics.mean(energies):.2f}")

    def clear_charts(self):
        for widget in self.chart_container.winfo_children():
            widget.destroy()

    def draw_mood_trend(self, rows=None):
        # default to last 30 days if rows is None
        if rows is None:
            rows = fetch_last_n_days(30)
        # prepare data: group by date, average mood_score
        if not rows:
            self.clear_charts()
            f = Figure(figsize=(6,4))
            ax = f.add_subplot(111)
            ax.text(0.5,0.5,"No data", ha="center")
            self._embed_figure(f)
            return
        df = pd.DataFrame(rows)
        df['entry_date'] = pd.to_datetime(df['entry_date'])
        agg = df.groupby('entry_date').agg({'mood_score':'mean'}).reset_index()
        agg = agg.sort_values('entry_date')
        dates = agg['entry_date'].dt.date.astype(str).tolist()
        scores = agg['mood_score'].tolist()
        self.clear_charts()
        f = Figure(figsize=(6,4))
        ax = f.add_subplot(111)
        ax.plot(dates, scores, marker='o', linestyle='-', linewidth=2)
        ax.set_title("Mood Trend (average mood score by date)")
        ax.set_ylabel("Mood Score (1-5)")
        #ax.set_xticklabels(dates, rotation=45, ha='right')
        ax.set_xticks(range(len(dates)))
        ax.set_xticklabels(dates, rotation=45, ha='right')

        ax.grid(True, linestyle='--', alpha=0.5)
        self._embed_figure(f)

    def draw_weekly_averages(self):
        rows = fetch_last_n_days(28)  # 4 weeks
        if not rows:
            messagebox.showinfo("No data", "No entries to plot.")
            return
        df = pd.DataFrame(rows)
        df['entry_date'] = pd.to_datetime(df['entry_date'])
        # week number relative to earliest date in window
        df['week'] = ((df['entry_date'] - df['entry_date'].min()).dt.days // 7) + 1
        agg = df.groupby('week').agg({
            'mood_score':'mean',
            'sleep_hours':'mean',
            'energy':'mean'
        }).reset_index()
        weeks = agg['week'].astype(str).tolist()
        mood = agg['mood_score'].tolist()
        sleep = agg['sleep_hours'].tolist()
        energy = agg['energy'].tolist()
        self.clear_charts()
        f = Figure(figsize=(7,4))
        ax = f.add_subplot(111)
        x = range(len(weeks))
        ax.plot(x, mood, label='Mood', marker='o')
        ax.plot(x, sleep, label='Sleep (hrs)', marker='s')
        ax.plot(x, energy, label='Energy', marker='^')
        ax.set_xticks(x)
        ax.set_xticklabels([f'W{w}' for w in weeks])
        ax.set_title("Weekly Averages (last 4 weeks)")
        ax.legend()
        ax.grid(True, linestyle='--', alpha=0.5)
        self._embed_figure(f)

    def draw_sleep_energy(self):
        rows = fetch_last_n_days(60)
        if not rows:
            messagebox.showinfo("No data", "No entries to plot.")
            return
        df = pd.DataFrame(rows)
        df['sleep_hours'] = df['sleep_hours'].astype(float)
        df['energy'] = df['energy'].astype(int)
        x = df['sleep_hours'].tolist()
        y = df['energy'].tolist()
        # simple linear regression for trend line
        if len(x) >= 2:
            # compute slope & intercept
            slope = statistics.pstdev(y) / statistics.pstdev(x) if statistics.pstdev(x) > 0 else 0
            # fallback regression using pandas polyfit
            try:
                m, b = pd.np.polyfit(x, y, 1)  # noqa: PD111 (pandas exposes numpy)
            except Exception:
                # fallback: manual simple regression
                m = 0
                b = statistics.mean(y) if y else 0
        else:
            m, b = 0, statistics.mean(y) if y else 0
        self.clear_charts()
        f = Figure(figsize=(6,4))
        ax = f.add_subplot(111)
        ax.scatter(x, y, alpha=0.7)
        # draw line
        xs = sorted(x)
        ys = [m*xi + b for xi in xs]
        if xs:
            ax.plot(xs, ys, color='red', linewidth=1)
        ax.set_xlabel("Sleep Hours")
        ax.set_ylabel("Energy (1-10)")
        ax.set_title("Sleep vs Energy (last 60 days)")
        ax.grid(True, linestyle='--', alpha=0.5)
        self._embed_figure(f)

    def _embed_figure(self, fig: Figure):
        canvas = FigureCanvasTkAgg(fig, master=self.chart_container)
        canvas.draw()
        widget = canvas.get_tk_widget()
        widget.pack(fill=tk.BOTH, expand=True)

    # -----------------------
    # CSV Export / Import
    # -----------------------
    def export_csv(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV","*.csv")])
        if not path:
            return
        # export current filter
        s = self.filter_start.get().strip()
        e = self.filter_end.get().strip()
        if s and e and parse_date(s) and parse_date(e):
            rows = fetch_entries(s, e)
        else:
            rows = fetch_entries()
        # write CSV
        with open(path, "w", newline='', encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["id","entry_date","mood","mood_score","sleep_hours","energy","notes","created_at"])
            for r in rows:
                writer.writerow([r[k] for k in ["id","entry_date","mood","mood_score","sleep_hours","energy","notes","created_at"]])
        messagebox.showinfo("Exported", f"Exported {len(rows)} rows to {path}")

    def import_csv(self):
        path = filedialog.askopenfilename(filetypes=[("CSV","*.csv")])
        if not path:
            return
        # Ask whether to append or replace
        mode = messagebox.askquestion("Import mode", "Append to existing data? (No => replace all entries)")
        try:
            df = pd.read_csv(path)
        except Exception as e:
            messagebox.showerror("CSV error", f"Could not read CSV: {e}")
            return
        required = {"entry_date","mood","mood_score","sleep_hours","energy"}
        if not required.issubset(set(df.columns)):
            messagebox.showerror("CSV format", f"CSV must include columns: {required}")
            return
        if mode == 'no':
            # delete all entries then insert
            conn = get_conn()
            cur = conn.cursor()
            cur.execute("DELETE FROM entries")
            conn.commit()
            conn.close()
        # insert rows
        inserted = 0
        for _, row in df.iterrows():
            try:
                entry_date = str(row['entry_date'])
                mood = str(row['mood'])
                mood_score = int(row['mood_score'])
                sleep_hours = float(row['sleep_hours'])
                energy = int(row['energy'])
                notes = str(row['notes']) if 'notes' in row else ''
                insert_entry(entry_date, mood, mood_score, sleep_hours, energy, notes)
                inserted += 1
            except Exception:
                continue
        messagebox.showinfo("Imported", f"Imported {inserted} rows from {os.path.basename(path)}")
        self.refresh_table()

# -----------------------
# Run
# -----------------------
def main():
    app = WellnessApp()
    app.mainloop()

if __name__ == "__main__":
    main()
