"""Tkinter GUI for MetabWatch (Windows-first)."""

from __future__ import annotations

import os
import queue
import subprocess
import sys
import tkinter as tk
import webbrowser
from collections.abc import Callable
from datetime import date, datetime
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext, ttk

from metabwatch.gui.runner import PipelineRunner, RunnerState
from metabwatch.gui.starter import (
    DEFAULT_CONFIG_FOLDER_NAME,
    RP_MIN_AREA,
    RP_MZ_TOLERANCE_PPM,
    RP_RT_TOLERANCE,
    RP_TARGETED_REGEX,
    RP_TOP_N,
    RP_UNTARGETED_REGEX,
    StarterWriteResult,
    default_sample_name_regex,
    next_available_config_dir,
    requested_config_dir,
    settings_from_form,
    write_rp_starter_folder,
)
from metabwatch.gui.tooltip import MAIN_HOVER, STARTER_HOVER, HoverTooltip, add_hover
from metabwatch.gui.validation import GuiRunRequest, preset_summary_text
from metabwatch.presets import METHOD_KEYS, PRESET_SPECS


def _stamp_log_line(
    line: str, now: datetime, last_date: date | None, *, separator: bool = False
) -> tuple[str, date]:
    """Prefix a log line with ``HH:MM:SS``; include the date on day change or run separator."""
    if separator or now.date() != last_date:
        prefix = now.strftime("%Y-%m-%d %H:%M:%S")
    else:
        prefix = now.strftime("%H:%M:%S")
    return f"{prefix} {line}", now.date()


class MetabWatchApp(ttk.Frame):
    """Main application frame."""

    def __init__(
        self,
        master: tk.Tk,
        *,
        config_path: str | None = None,
        log_timestamps: bool = True,
    ) -> None:
        super().__init__(master, padding=12)
        self.master = master
        self.runner = PipelineRunner()
        self._tooltips: list[HoverTooltip] = []
        self._log_timestamps = log_timestamps
        self._log_last_date: date | None = None

        self.source_var = tk.StringVar(value="preset")
        self.method_var = tk.StringVar(value="hilic_metab_pnnl")
        self.search_var = tk.StringVar(value="targeted")
        self.polarity_var = tk.StringVar(value="auto")
        self.project_id_var = tk.StringVar()
        self.exclude_mz_var = tk.StringVar()
        self.input_var = tk.StringVar()
        self.output_var = tk.StringVar()
        self.config_var = tk.StringVar()
        self.run_mode_var = tk.StringVar(value="watch")
        self.force_var = tk.BooleanVar(value=False)
        self.status_var = tk.StringVar(value="Status: Idle")
        self.summary_var = tk.StringVar()

        self._build()
        self._bind_traces()
        self._update_source_enabled()
        self._update_summary()
        self._set_running_ui(False)
        if config_path:
            self._prefill_config(config_path)
        self.after(150, self._drain_log)

    def _prefill_config(self, config_path: str) -> None:
        """Select Custom JSON and set the config path (launcher / CLI prefill)."""
        path = str(Path(config_path).expanduser().resolve())
        self.source_var.set("json")
        self.config_var.set(path)
        self._update_source_enabled()
        self.status_var.set(f"Status: Idle (config: {Path(path).name})")

    def _build(self) -> None:
        self.grid(sticky="nsew")
        self.master.columnconfigure(0, weight=1)
        self.master.rowconfigure(0, weight=1)
        self.columnconfigure(1, weight=1)

        row = 0

        # Config source
        self.config_source_label = ttk.Label(self, text="Config source")
        self.config_source_label.grid(row=row, column=0, sticky="w", pady=2)
        src_frame = ttk.Frame(self)
        src_frame.grid(row=row, column=1, sticky="w", pady=2)
        self.source_preset_rb = ttk.Radiobutton(
            src_frame,
            text="Preset shortcuts",
            variable=self.source_var,
            value="preset",
            command=self._update_source_enabled,
        )
        self.source_preset_rb.pack(side=tk.LEFT, padx=(0, 12))
        self.source_json_rb = ttk.Radiobutton(
            src_frame,
            text="Custom JSON",
            variable=self.source_var,
            value="json",
            command=self._update_source_enabled,
        )
        self.source_json_rb.pack(side=tk.LEFT)
        row += 1

        # Preset section
        self.preset_frame = ttk.LabelFrame(self, text="Preset", padding=8)
        self.preset_frame.grid(row=row, column=0, columnspan=3, sticky="ew", pady=6)
        self.preset_frame.columnconfigure(1, weight=1)
        prow = 0

        self.method_preset_label = ttk.Label(self.preset_frame, text="Method preset")
        self.method_preset_label.grid(row=prow, column=0, sticky="w", pady=2)
        self._method_labels = {
            key: PRESET_SPECS[key]["display_name"] for key in METHOD_KEYS
        }
        self._method_keys_by_label = {
            label: key for key, label in self._method_labels.items()
        }
        self.method_name_var = tk.StringVar(
            value=self._method_labels[self.method_var.get()]
        )
        self.method_combo = ttk.Combobox(
            self.preset_frame,
            textvariable=self.method_name_var,
            values=[self._method_labels[key] for key in METHOD_KEYS],
            state="readonly",
        )
        self.method_combo.grid(row=prow, column=1, columnspan=2, sticky="ew", pady=2)
        self.method_combo.bind("<<ComboboxSelected>>", self._on_method_selected)
        prow += 1

        self.search_label = ttk.Label(self.preset_frame, text="Search")
        self.search_label.grid(row=prow, column=0, sticky="w", pady=2)
        search_frame = ttk.Frame(self.preset_frame)
        search_frame.grid(row=prow, column=1, sticky="w", pady=2)
        self.search_targeted = ttk.Radiobutton(
            search_frame,
            text="Targeted",
            variable=self.search_var,
            value="targeted",
            command=self._update_summary,
        )
        self.search_targeted.pack(side=tk.LEFT, padx=(0, 12))
        self.search_untargeted = ttk.Radiobutton(
            search_frame,
            text="Untargeted",
            variable=self.search_var,
            value="untargeted",
            command=self._update_summary,
        )
        self.search_untargeted.pack(side=tk.LEFT)
        prow += 1

        self.project_id_label = ttk.Label(self.preset_frame, text="Run filter")
        self.project_id_label.grid(row=prow, column=0, sticky="w", pady=2)
        self.project_id_entry = ttk.Entry(
            self.preset_frame, textvariable=self.project_id_var
        )
        self.project_id_entry.grid(row=prow, column=1, sticky="ew", pady=2)
        prow += 1

        self.exclude_mz_label = ttk.Label(self.preset_frame, text="Exclude m/z")
        self.exclude_mz_label.grid(row=prow, column=0, sticky="w", pady=2)
        self.exclude_mz_entry = ttk.Entry(
            self.preset_frame, textvariable=self.exclude_mz_var
        )
        self.exclude_mz_entry.grid(row=prow, column=1, sticky="ew", pady=2, padx=(0, 6))
        self.exclude_mz_browse = ttk.Button(
            self.preset_frame, text="Browse…", command=self._browse_exclude_mz
        )
        self.exclude_mz_browse.grid(row=prow, column=2, pady=2)
        self._exclude_mz_row = prow
        prow += 1

        self.polarity_label = ttk.Label(self.preset_frame, text="Polarity")
        self.polarity_label.grid(row=prow, column=0, sticky="w", pady=2)
        polarity_frame = ttk.Frame(self.preset_frame)
        polarity_frame.grid(row=prow, column=1, sticky="w", pady=2)
        self.polarity_auto = ttk.Radiobutton(
            polarity_frame,
            text="Auto",
            variable=self.polarity_var,
            value="auto",
        )
        self.polarity_auto.pack(side=tk.LEFT, padx=(0, 12))
        self.polarity_positive = ttk.Radiobutton(
            polarity_frame,
            text="Positive",
            variable=self.polarity_var,
            value="positive",
        )
        self.polarity_positive.pack(side=tk.LEFT, padx=(0, 12))
        self.polarity_negative = ttk.Radiobutton(
            polarity_frame,
            text="Negative",
            variable=self.polarity_var,
            value="negative",
        )
        self.polarity_negative.pack(side=tk.LEFT)
        prow += 1

        self.input_folder_label = ttk.Label(self.preset_frame, text="Input folder")
        self.input_folder_label.grid(row=prow, column=0, sticky="w", pady=2)
        self.input_entry = ttk.Entry(self.preset_frame, textvariable=self.input_var)
        self.input_entry.grid(row=prow, column=1, sticky="ew", pady=2, padx=(0, 6))
        self.input_browse = ttk.Button(
            self.preset_frame, text="Browse…", command=self._browse_input
        )
        self.input_browse.grid(row=prow, column=2, pady=2)
        prow += 1

        self.output_folder_label = ttk.Label(self.preset_frame, text="Output folder")
        self.output_folder_label.grid(row=prow, column=0, sticky="w", pady=2)
        self.output_entry = ttk.Entry(self.preset_frame, textvariable=self.output_var)
        self.output_entry.grid(row=prow, column=1, sticky="ew", pady=2, padx=(0, 6))
        self.output_browse = ttk.Button(
            self.preset_frame, text="Browse…", command=self._browse_output
        )
        self.output_browse.grid(row=prow, column=2, pady=2)
        prow += 1

        self.summary_label = ttk.Label(
            self.preset_frame,
            textvariable=self.summary_var,
            foreground="#444444",
            wraplength=640,
        )
        self.summary_label.grid(row=prow, column=0, columnspan=3, sticky="w", pady=(4, 0))
        row += 1

        # JSON section
        self.json_frame = ttk.LabelFrame(self, text="Custom JSON", padding=8)
        self.json_frame.grid(row=row, column=0, columnspan=3, sticky="ew", pady=6)
        self.json_frame.columnconfigure(1, weight=1)
        self.config_file_label = ttk.Label(self.json_frame, text="Config file")
        self.config_file_label.grid(row=0, column=0, sticky="w", pady=2)
        self.config_entry = ttk.Entry(self.json_frame, textvariable=self.config_var)
        self.config_entry.grid(row=0, column=1, sticky="ew", pady=2, padx=(0, 6))
        self.config_browse = ttk.Button(
            self.json_frame, text="Browse…", command=self._browse_config
        )
        self.config_browse.grid(row=0, column=2, pady=2)
        ttk.Label(
            self.json_frame,
            text="Need a different compound list or settings? Use Create "
            "custom config. Already have a config file? Use Browse.",
            foreground="#444444",
            wraplength=640,
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self.starter_btn = ttk.Button(
            self.json_frame,
            text="Create custom config…",
            command=self._open_starter_dialog,
        )
        self.starter_btn.grid(row=2, column=0, columnspan=3, sticky="w", pady=(8, 0))
        row += 1

        # Run options
        run_frame = ttk.LabelFrame(self, text="Run options", padding=8)
        run_frame.grid(row=row, column=0, columnspan=3, sticky="ew", pady=6)
        mode_frame = ttk.Frame(run_frame)
        mode_frame.pack(anchor="w")
        self.watch_rb = ttk.Radiobutton(
            mode_frame,
            text="Watch continuously",
            variable=self.run_mode_var,
            value="watch",
        )
        self.watch_rb.pack(side=tk.LEFT, padx=(0, 12))
        self.once_rb = ttk.Radiobutton(
            mode_frame,
            text="Process once",
            variable=self.run_mode_var,
            value="once",
        )
        self.once_rb.pack(side=tk.LEFT)
        self.force_cb = ttk.Checkbutton(
            run_frame,
            text="Force reprocess",
            variable=self.force_var,
        )
        self.force_cb.pack(anchor="w", pady=(6, 0))
        row += 1

        # Buttons
        btn_frame = ttk.Frame(self)
        btn_frame.grid(row=row, column=0, columnspan=3, sticky="w", pady=6)
        self.start_btn = ttk.Button(btn_frame, text="Start", command=self._on_start)
        self.start_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.stop_btn = ttk.Button(btn_frame, text="Stop", command=self._on_stop)
        self.stop_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.dash_btn = ttk.Button(
            btn_frame, text="Open dashboard", command=self._open_dashboard
        )
        self.dash_btn.pack(side=tk.LEFT, padx=(0, 6))
        self.out_btn = ttk.Button(
            btn_frame, text="Open output", command=self._open_output
        )
        self.out_btn.pack(side=tk.LEFT)
        row += 1

        ttk.Label(self, textvariable=self.status_var).grid(
            row=row, column=0, columnspan=3, sticky="w", pady=(0, 4)
        )
        row += 1

        # Log
        log_frame = ttk.LabelFrame(self, text="Log", padding=4)
        log_frame.grid(row=row, column=0, columnspan=3, sticky="nsew", pady=4)
        self.rowconfigure(row, weight=1)
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        self.log = scrolledtext.ScrolledText(
            log_frame, height=16, wrap=tk.WORD, state=tk.DISABLED, font=("Consolas", 9)
        )
        self.log.grid(row=0, column=0, sticky="nsew")
        self.save_log_btn = ttk.Button(
            log_frame, text="Save log", command=self._save_log
        )
        self.save_log_btn.grid(row=1, column=0, sticky="w", pady=(4, 0))
        self._attach_hover_notes()

    def _attach_hover_notes(self) -> None:
        """Delayed hover copy on option labels and matching controls."""
        add_hover(
            self._tooltips,
            self.config_source_label,
            text=MAIN_HOVER["config_source"],
        )
        add_hover(
            self._tooltips,
            self.source_preset_rb,
            text=MAIN_HOVER["preset_shortcuts"],
        )
        add_hover(
            self._tooltips,
            self.source_json_rb,
            text=MAIN_HOVER["custom_json"],
        )
        add_hover(
            self._tooltips,
            self.method_preset_label,
            self.method_combo,
            text=MAIN_HOVER["method_preset"],
        )
        add_hover(
            self._tooltips,
            self.search_label,
            self.search_targeted,
            self.search_untargeted,
            text=MAIN_HOVER["search"],
        )
        add_hover(
            self._tooltips,
            self.project_id_label,
            self.project_id_entry,
            text=MAIN_HOVER["project_id"],
        )
        add_hover(
            self._tooltips,
            self.exclude_mz_label,
            self.exclude_mz_entry,
            self.exclude_mz_browse,
            text=MAIN_HOVER["exclude_mz"],
        )
        add_hover(
            self._tooltips,
            self.polarity_label,
            self.polarity_auto,
            self.polarity_positive,
            self.polarity_negative,
            text=MAIN_HOVER["polarity"],
        )
        add_hover(
            self._tooltips,
            self.input_folder_label,
            self.input_entry,
            text=MAIN_HOVER["input_folder"],
        )
        add_hover(
            self._tooltips,
            self.output_folder_label,
            self.output_entry,
            text=MAIN_HOVER["output_folder"],
        )
        add_hover(
            self._tooltips,
            self.config_file_label,
            self.config_entry,
            text=MAIN_HOVER["config_file"],
        )
        add_hover(
            self._tooltips,
            self.starter_btn,
            text=MAIN_HOVER["create_custom_config"],
        )
        add_hover(self._tooltips, self.watch_rb, text=MAIN_HOVER["watch"])
        add_hover(self._tooltips, self.once_rb, text=MAIN_HOVER["process_once"])
        add_hover(
            self._tooltips, self.force_cb, text=MAIN_HOVER["force_reprocess"]
        )

    def _bind_traces(self) -> None:
        self.method_var.trace_add("write", lambda *_: self._update_summary())
        self.search_var.trace_add("write", lambda *_: self._update_summary())

    def _update_summary(self) -> None:
        self.summary_var.set(
            preset_summary_text(self.method_var.get(), self.search_var.get())
        )
        self._sync_exclude_mz_row()

    def _sync_exclude_mz_row(self) -> None:
        """Show the exclusion-list row only for untargeted preset runs."""
        if self.search_var.get() == "untargeted":
            self.exclude_mz_label.grid(
                row=self._exclude_mz_row, column=0, sticky="w", pady=2
            )
            self.exclude_mz_entry.grid(
                row=self._exclude_mz_row,
                column=1,
                sticky="ew",
                pady=2,
                padx=(0, 6),
            )
            self.exclude_mz_browse.grid(row=self._exclude_mz_row, column=2, pady=2)
        else:
            self.exclude_mz_label.grid_remove()
            self.exclude_mz_entry.grid_remove()
            self.exclude_mz_browse.grid_remove()

    def _browse_exclude_mz(self) -> None:
        path = filedialog.askopenfilename(
            title="Select m/z exclusion list",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
        )
        if path:
            self.exclude_mz_var.set(path)

    def _on_method_selected(self, _event: object | None = None) -> None:
        key = self._method_keys_by_label.get(self.method_name_var.get())
        if key:
            self.method_var.set(key)

    def _update_source_enabled(self) -> None:
        preset = self.source_var.get() == "preset"
        preset_state = tk.NORMAL if preset else tk.DISABLED
        json_state = tk.DISABLED if preset else tk.NORMAL

        for widget in (
            self.search_targeted,
            self.search_untargeted,
            self.project_id_entry,
            self.exclude_mz_entry,
            self.exclude_mz_browse,
            self.polarity_auto,
            self.polarity_positive,
            self.polarity_negative,
            self.input_entry,
            self.input_browse,
            self.output_entry,
            self.output_browse,
        ):
            widget.configure(state=preset_state)

        # Combobox uses readonly (not normal) so the list cannot be typed over.
        self.method_combo.configure(state="readonly" if preset else tk.DISABLED)
        self.config_entry.configure(state=json_state)
        self.config_browse.configure(state=json_state)
        # Starter writer stays available so lab users can discover it while
        # still on Preset shortcuts.
        self.starter_btn.configure(state=tk.NORMAL)

    def _browse_input(self) -> None:
        path = filedialog.askdirectory(title="Select input folder (Thermo .raw files)")
        if path:
            self.input_var.set(path)

    def _browse_output(self) -> None:
        path = filedialog.askdirectory(title="Select output folder")
        if path:
            self.output_var.set(path)

    def _browse_config(self) -> None:
        path = filedialog.askopenfilename(
            title="Select pipeline config JSON",
            filetypes=[("JSON files", "*.json"), ("All files", "*.*")],
        )
        if path:
            self.config_var.set(path)

    def _open_starter_dialog(self) -> None:
        StarterConfigDialog(
            self.winfo_toplevel(),
            initial_input=self.input_var.get(),
            initial_output=self.output_var.get(),
            on_saved=self._on_starter_saved,
        )

    def _on_starter_saved(self, result: StarterWriteResult) -> None:
        self._prefill_config(str(result.config_path))
        names = "\n".join(f"  {path.name}" for path in result.written)
        messagebox.showinfo(
            "Custom config saved",
            "Saved:\n"
            f"{result.dest_dir}\n\n"
            f"{names}\n\n"
            "Config source is now Custom JSON. Read README.txt in that folder. "
            "For a targeted run, add compounds to monitored_compounds.csv "
            "before Start (it is blank on purpose).",
        )

    def _build_request(self) -> GuiRunRequest:
        return GuiRunRequest(
            source="preset" if self.source_var.get() == "preset" else "json",
            method=self.method_var.get(),
            search=self.search_var.get(),
            polarity=self.polarity_var.get(),
            project_id=self.project_id_var.get(),
            exclude_mz=self.exclude_mz_var.get(),
            input_folder=self.input_var.get(),
            output_folder=self.output_var.get(),
            config_path=self.config_var.get(),
            once=self.run_mode_var.get() == "once",
            force_reprocess=bool(self.force_var.get()),
        )

    def _on_start(self) -> None:
        if self.runner.is_running:
            messagebox.showinfo("MetabWatch", "A run is already in progress.")
            return
        request = self._build_request()
        try:
            self.runner.start(request, on_finished=self._on_finished)
        except ValueError as exc:
            messagebox.showerror("Invalid settings", str(exc))
            return
        except Exception as exc:  # pragma: no cover
            messagebox.showerror("Failed to start", str(exc))
            return

        self._append_log("---", separator=True)
        mode = "once" if request.once else "watch"
        src = "preset" if request.source == "preset" else "JSON config"
        self.status_var.set(f"Status: Running ({src}, {mode})…")
        self._set_running_ui(True)

    def _on_stop(self) -> None:
        if not self.runner.is_running:
            return
        self.runner.request_stop()
        self.status_var.set("Status: Stopping (after current file)…")

    def _on_finished(self, state: RunnerState) -> None:
        # Called from worker thread — schedule UI update on main thread.
        self.after(0, lambda: self._finish_ui(state))

    def _finish_ui(self, state: RunnerState) -> None:
        self._set_running_ui(False)
        if state.error:
            self.status_var.set(f"Status: Error — {state.error}")
        elif state.exit_code == 0:
            self.status_var.set("Status: Done")
        else:
            self.status_var.set(f"Status: Finished with errors (exit {state.exit_code})")

    def _set_running_ui(self, running: bool) -> None:
        self.start_btn.configure(state=tk.DISABLED if running else tk.NORMAL)
        self.stop_btn.configure(state=tk.NORMAL if running else tk.DISABLED)
        # Disable source switching while running
        src_state = tk.DISABLED if running else tk.NORMAL
        self.source_preset_rb.configure(state=src_state)
        self.source_json_rb.configure(state=src_state)
        if running:
            # Lock form fields for the active source
            for widget in (
                self.method_combo,
                self.search_targeted,
                self.search_untargeted,
                self.project_id_entry,
                self.exclude_mz_entry,
                self.exclude_mz_browse,
                self.polarity_auto,
                self.polarity_positive,
                self.polarity_negative,
                self.input_entry,
                self.input_browse,
                self.output_entry,
                self.output_browse,
                self.config_entry,
                self.config_browse,
                self.starter_btn,
            ):
                widget.configure(state=tk.DISABLED)
        else:
            self._update_source_enabled()

    def _drain_log(self) -> None:
        try:
            while True:
                line = self.runner.log_queue.get_nowait()
                self._append_log(line)
        except queue.Empty:
            pass
        self.after(150, self._drain_log)

    def _append_log(self, line: str, *, separator: bool = False) -> None:
        if self._log_timestamps:
            line, self._log_last_date = _stamp_log_line(
                line, datetime.now(), self._log_last_date, separator=separator
            )
        self.log.configure(state=tk.NORMAL)
        self.log.insert(tk.END, line + "\n")
        self.log.see(tk.END)
        self.log.configure(state=tk.DISABLED)

    def _save_log(self) -> None:
        """Write the Log panel text to a file the user chooses."""
        initial = self.output_var.get().strip()
        dialog_kwargs: dict[str, str] = {}
        if initial and Path(initial).is_dir():
            dialog_kwargs["initialdir"] = initial
        path = filedialog.asksaveasfilename(
            title="Save log",
            defaultextension=".txt",
            filetypes=[("Text files", "*.txt"), ("All files", "*.*")],
            initialfile="metabwatch-log.txt",
            **dialog_kwargs,
        )
        if not path:
            return
        text = self.log.get("1.0", "end-1c")
        if text and not text.endswith("\n"):
            text += "\n"
        try:
            Path(path).write_text(text, encoding="utf-8")
        except OSError as exc:
            messagebox.showerror("Save log", str(exc))

    def _open_dashboard(self) -> None:
        path = self.runner.dashboard_path()
        if path is None:
            # Try resolve from form without running
            try:
                cfg = self.runner.state.config
                if cfg is None:
                    from metabwatch.gui.validation import resolve_config

                    cfg = resolve_config(self._build_request())
                path = cfg.synthesizer.html_output
            except Exception as exc:
                messagebox.showerror("Open dashboard", str(exc))
                return
        if not path.is_file():
            # Write the same waiting page used at pipeline start (if output is known).
            try:
                from metabwatch.synthesis.synthesizer import HTMLSynthesizer

                cfg = self.runner.state.config
                if cfg is None:
                    from metabwatch.gui.validation import resolve_config

                    cfg = resolve_config(self._build_request())
                HTMLSynthesizer(
                    output_dirs=(cfg.synthesizer.output_dir,),
                    html_output=path,
                    mz_tolerance_ppm=cfg.synthesizer.mz_tolerance_ppm,
                    rt_tolerance=cfg.synthesizer.rt_tolerance,
                    untargeted_mode=(cfg.search_space.mode == "untargeted"),
                ).write_placeholder_if_missing()
            except Exception as exc:
                messagebox.showinfo(
                    "Open dashboard",
                    f"Dashboard not found yet:\n{path}\n\n{exc}",
                )
                return
            if not path.is_file():
                messagebox.showinfo(
                    "Open dashboard",
                    f"Dashboard not found yet:\n{path}\n\nRun the pipeline first.",
                )
                return
        webbrowser.open(path.resolve().as_uri())

    def _open_output(self) -> None:
        path = self.runner.output_dir()
        if path is None:
            try:
                from metabwatch.gui.validation import resolve_config

                cfg = resolve_config(self._build_request())
                path = cfg.processor.output_dir
            except Exception as exc:
                messagebox.showerror("Open output", str(exc))
                return
        if not path.exists():
            try:
                path.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                messagebox.showerror("Open output", str(exc))
                return
        self._reveal_path(path)

    @staticmethod
    def _reveal_path(path: Path) -> None:
        path = path.resolve()
        if sys.platform == "win32":
            os.startfile(str(path))  # type: ignore[attr-defined]
        elif sys.platform == "darwin":
            subprocess.run(["open", str(path)], check=False)
        else:
            subprocess.run(["xdg-open", str(path)], check=False)


def _fmt_starter_number(value: float) -> str:
    """Format RP defaults without trailing .0 when the value is integral."""
    if float(value).is_integer():
        return str(int(value))
    return str(value)


class StarterConfigDialog(tk.Toplevel):
    """Popup form that writes a simplified JSON plus RP starter copies."""

    def __init__(
        self,
        master: tk.Misc,
        *,
        initial_input: str = "",
        initial_output: str = "",
        on_saved: Callable[[StarterWriteResult], None],
    ) -> None:
        super().__init__(master)
        self._on_saved = on_saved
        self._tooltips: list[HoverTooltip] = []
        self.title("Create a custom config")
        self.transient(master)
        self.resizable(True, True)
        self.minsize(900, 640)

        self.input_var = tk.StringVar(value=initial_input)
        self.output_var = tk.StringVar(value=initial_output)
        self.search_var = tk.StringVar(value="targeted")
        self.polarity_var = tk.StringVar(value="auto")
        self.project_id_var = tk.StringVar()
        self.mz_var = tk.StringVar(value=_fmt_starter_number(RP_MZ_TOLERANCE_PPM))
        self.rt_var = tk.StringVar(value=_fmt_starter_number(RP_RT_TOLERANCE))
        self.min_area_var = tk.StringVar(value=_fmt_starter_number(RP_MIN_AREA))
        self.regex_var = tk.StringVar(value=default_sample_name_regex(True))
        self.top_n_var = tk.StringVar(value=str(RP_TOP_N))
        self.exclude_mz_var = tk.StringVar()
        self.save_in_var = tk.StringVar()
        self.folder_name_var = tk.StringVar(value=DEFAULT_CONFIG_FOLDER_NAME)

        self._build()
        self._sync_mode_widgets()
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        self.grab_set()
        self.focus_set()

    def _build(self) -> None:
        body = ttk.Frame(self, padding=12)
        body.pack(fill=tk.BOTH, expand=True)
        body.columnconfigure(1, weight=1)

        ttk.Label(
            body,
            text=(
                "Creates a new folder with a custom JSON, a copy of a "
                "CoreMS TOML for starter use, and (targeted) a blank compound list to fill in. "
                "A README.txt in the folder has the next steps."
            ),
            wraplength=780,
            foreground="#444444",
        ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))

        row = 1
        self.input_folder_label = ttk.Label(body, text="Input folder (raw files)")
        self.input_folder_label.grid(row=row, column=0, sticky="w", pady=2)
        self.input_entry = ttk.Entry(body, textvariable=self.input_var, width=64)
        self.input_entry.grid(row=row, column=1, sticky="ew", pady=2, padx=(0, 6))
        ttk.Button(body, text="Browse…", command=self._browse_input).grid(
            row=row, column=2, pady=2
        )
        row += 1

        self.output_folder_label = ttk.Label(body, text="Output folder (results)")
        self.output_folder_label.grid(row=row, column=0, sticky="w", pady=2)
        self.output_entry = ttk.Entry(body, textvariable=self.output_var, width=64)
        self.output_entry.grid(row=row, column=1, sticky="ew", pady=2, padx=(0, 6))
        ttk.Button(body, text="Browse…", command=self._browse_output).grid(
            row=row, column=2, pady=2
        )
        row += 1

        self.search_mode_label = ttk.Label(body, text="Search mode")
        self.search_mode_label.grid(row=row, column=0, sticky="w", pady=2)
        mode_frame = ttk.Frame(body)
        mode_frame.grid(row=row, column=1, sticky="w", pady=2)
        self.search_targeted = ttk.Radiobutton(
            mode_frame,
            text="Targeted",
            variable=self.search_var,
            value="targeted",
            command=self._sync_mode_widgets,
        )
        self.search_targeted.pack(side=tk.LEFT, padx=(0, 12))
        self.search_untargeted = ttk.Radiobutton(
            mode_frame,
            text="Untargeted",
            variable=self.search_var,
            value="untargeted",
            command=self._sync_mode_widgets,
        )
        self.search_untargeted.pack(side=tk.LEFT)
        row += 1

        self.project_id_label = ttk.Label(body, text="Run filter")
        self.project_id_label.grid(row=row, column=0, sticky="w", pady=2)
        self.project_id_entry = ttk.Entry(body, textvariable=self.project_id_var)
        self.project_id_entry.grid(row=row, column=1, sticky="ew", pady=2)
        row += 1

        self.polarity_label = ttk.Label(body, text="Polarity")
        self.polarity_label.grid(row=row, column=0, sticky="w", pady=2)
        polarity_frame = ttk.Frame(body)
        polarity_frame.grid(row=row, column=1, sticky="w", pady=2)
        self.polarity_auto = ttk.Radiobutton(
            polarity_frame,
            text="Auto",
            variable=self.polarity_var,
            value="auto",
        )
        self.polarity_auto.pack(side=tk.LEFT, padx=(0, 12))
        self.polarity_positive = ttk.Radiobutton(
            polarity_frame,
            text="Positive",
            variable=self.polarity_var,
            value="positive",
        )
        self.polarity_positive.pack(side=tk.LEFT, padx=(0, 12))
        self.polarity_negative = ttk.Radiobutton(
            polarity_frame,
            text="Negative",
            variable=self.polarity_var,
            value="negative",
        )
        self.polarity_negative.pack(side=tk.LEFT)
        row += 1

        self.mz_label = ttk.Label(body, text="m/z tolerance (ppm)")
        self.mz_label.grid(row=row, column=0, sticky="w", pady=2)
        self.mz_entry = ttk.Entry(body, textvariable=self.mz_var, width=12)
        self.mz_entry.grid(row=row, column=1, sticky="w", pady=2)
        row += 1

        self.rt_label = ttk.Label(body, text="RT tolerance (minutes)")
        self.rt_label.grid(row=row, column=0, sticky="w", pady=2)
        self.rt_entry = ttk.Entry(body, textvariable=self.rt_var, width=12)
        self.rt_entry.grid(row=row, column=1, sticky="w", pady=2)
        row += 1

        self.min_area_label = ttk.Label(body, text="Minimum peak area")
        self.min_area_label.grid(row=row, column=0, sticky="w", pady=2)
        self.min_area_entry = ttk.Entry(body, textvariable=self.min_area_var, width=12)
        self.min_area_entry.grid(row=row, column=1, sticky="w", pady=2)
        row += 1

        self.regex_label = ttk.Label(body, text="Sample-name filter (regex)")
        self.regex_label.grid(row=row, column=0, sticky="w", pady=2)
        self.regex_entry = ttk.Entry(body, textvariable=self.regex_var)
        self.regex_entry.grid(row=row, column=1, columnspan=2, sticky="ew", pady=2)
        row += 1

        self.top_n_label = ttk.Label(body, text="Top N peaks (untargeted)")
        self.top_n_label.grid(row=row, column=0, sticky="w", pady=2)
        self.top_n_entry = ttk.Entry(body, textvariable=self.top_n_var, width=12)
        self.top_n_entry.grid(row=row, column=1, sticky="w", pady=2)
        self._top_n_row = row
        row += 1

        self.exclude_mz_label = ttk.Label(body, text="Exclude m/z (optional)")
        self.exclude_mz_label.grid(row=row, column=0, sticky="w", pady=2)
        self.exclude_mz_entry = ttk.Entry(body, textvariable=self.exclude_mz_var, width=64)
        self.exclude_mz_entry.grid(
            row=row, column=1, sticky="ew", pady=2, padx=(0, 6)
        )
        self.exclude_mz_browse = ttk.Button(
            body, text="Browse…", command=self._browse_exclude_mz
        )
        self.exclude_mz_browse.grid(row=row, column=2, pady=2)
        self._exclude_mz_row = row
        row += 1

        self.save_in_label = ttk.Label(body, text="Save in")
        self.save_in_label.grid(row=row, column=0, sticky="w", pady=2)
        self.save_in_entry = ttk.Entry(body, textvariable=self.save_in_var, width=64)
        self.save_in_entry.grid(
            row=row, column=1, sticky="ew", pady=2, padx=(0, 6)
        )
        ttk.Button(body, text="Browse…", command=self._browse_save_in).grid(
            row=row, column=2, pady=2
        )
        row += 1

        self.folder_name_label = ttk.Label(body, text="New folder name")
        self.folder_name_label.grid(row=row, column=0, sticky="w", pady=2)
        self.folder_name_entry = ttk.Entry(body, textvariable=self.folder_name_var)
        self.folder_name_entry.grid(
            row=row, column=1, columnspan=2, sticky="ew", pady=2
        )
        row += 1

        ttk.Label(
            body,
            text="A new folder is created. Existing folders are not overwritten.",
            foreground="#444444",
        ).grid(row=row, column=0, columnspan=3, sticky="w", pady=(0, 4))
        row += 1

        btn_frame = ttk.Frame(body)
        btn_frame.grid(row=row, column=0, columnspan=3, sticky="e", pady=(12, 0))
        ttk.Button(btn_frame, text="Cancel", command=self.destroy).pack(
            side=tk.RIGHT, padx=(6, 0)
        )
        ttk.Button(
            btn_frame,
            text="Save config",
            command=self._on_save,
        ).pack(side=tk.RIGHT)
        self._attach_hover_notes()

    def _attach_hover_notes(self) -> None:
        add_hover(
            self._tooltips,
            self.input_folder_label,
            self.input_entry,
            text=STARTER_HOVER["input_folder"],
        )
        add_hover(
            self._tooltips,
            self.output_folder_label,
            self.output_entry,
            text=STARTER_HOVER["output_folder"],
        )
        add_hover(
            self._tooltips,
            self.search_mode_label,
            self.search_targeted,
            self.search_untargeted,
            text=STARTER_HOVER["search_mode"],
        )
        add_hover(
            self._tooltips,
            self.project_id_label,
            self.project_id_entry,
            text=STARTER_HOVER["project_id"],
        )
        add_hover(
            self._tooltips,
            self.polarity_label,
            self.polarity_auto,
            self.polarity_positive,
            self.polarity_negative,
            text=STARTER_HOVER["polarity"],
        )
        add_hover(
            self._tooltips, self.mz_label, self.mz_entry, text=STARTER_HOVER["mz"]
        )
        add_hover(
            self._tooltips, self.rt_label, self.rt_entry, text=STARTER_HOVER["rt"]
        )
        add_hover(
            self._tooltips,
            self.min_area_label,
            self.min_area_entry,
            text=STARTER_HOVER["min_area"],
        )
        add_hover(
            self._tooltips,
            self.regex_label,
            self.regex_entry,
            text=STARTER_HOVER["sample_regex"],
        )
        add_hover(
            self._tooltips,
            self.top_n_label,
            self.top_n_entry,
            text=STARTER_HOVER["top_n"],
        )
        add_hover(
            self._tooltips,
            self.exclude_mz_label,
            self.exclude_mz_entry,
            self.exclude_mz_browse,
            text=STARTER_HOVER["exclude_mz"],
        )
        add_hover(
            self._tooltips,
            self.save_in_label,
            self.save_in_entry,
            text=STARTER_HOVER["save_in"],
        )
        add_hover(
            self._tooltips,
            self.folder_name_label,
            self.folder_name_entry,
            text=STARTER_HOVER["folder_name"],
        )

    def _sync_mode_widgets(self) -> None:
        targeted = self.search_var.get() == "targeted"
        current = self.regex_var.get().strip()
        if current in {"", RP_TARGETED_REGEX, RP_UNTARGETED_REGEX}:
            self.regex_var.set(default_sample_name_regex(targeted))
        if targeted:
            self.top_n_label.grid_remove()
            self.top_n_entry.grid_remove()
            self.exclude_mz_label.grid_remove()
            self.exclude_mz_entry.grid_remove()
            self.exclude_mz_browse.grid_remove()
        else:
            self.top_n_label.grid(
                row=self._top_n_row, column=0, sticky="w", pady=2
            )
            self.top_n_entry.grid(
                row=self._top_n_row, column=1, sticky="w", pady=2
            )
            self.exclude_mz_label.grid(
                row=self._exclude_mz_row, column=0, sticky="w", pady=2
            )
            self.exclude_mz_entry.grid(
                row=self._exclude_mz_row,
                column=1,
                sticky="ew",
                pady=2,
                padx=(0, 6),
            )
            self.exclude_mz_browse.grid(row=self._exclude_mz_row, column=2, pady=2)
        self._fit_dialog()

    def _fit_dialog(self) -> None:
        """Grow the window so Save/Cancel stay visible after layout changes."""
        self.update_idletasks()
        width = max(self.winfo_width(), 960)
        height = max(self.winfo_reqheight(), 640)
        self.geometry(f"{width}x{height}")

    def _browse_input(self) -> None:
        path = filedialog.askdirectory(
            title="Select input folder (Thermo .raw files)",
            parent=self,
        )
        if path:
            self.input_var.set(path)

    def _browse_output(self) -> None:
        path = filedialog.askdirectory(
            title="Select output folder",
            parent=self,
        )
        if path:
            self.output_var.set(path)

    def _browse_exclude_mz(self) -> None:
        path = filedialog.askopenfilename(
            title="Select m/z exclusion list",
            filetypes=[("CSV files", "*.csv"), ("All files", "*.*")],
            parent=self,
        )
        if path:
            self.exclude_mz_var.set(path)

    def _browse_save_in(self) -> None:
        path = filedialog.askdirectory(
            title="Choose where to create the new config folder",
            parent=self,
        )
        if path:
            self.save_in_var.set(path)

    def _on_save(self) -> None:
        targeted = self.search_var.get() == "targeted"
        try:
            settings = settings_from_form(
                input_folder=self.input_var.get(),
                output_folder=self.output_var.get(),
                targeted=targeted,
                mz_tolerance_ppm=self.mz_var.get(),
                rt_tolerance=self.rt_var.get(),
                min_area=self.min_area_var.get(),
                sample_name_regex=self.regex_var.get(),
                top_n=self.top_n_var.get(),
                polarity=self.polarity_var.get(),
                project_id=self.project_id_var.get(),
                exclude_mz=self.exclude_mz_var.get(),
            )
            requested = requested_config_dir(
                self.save_in_var.get(),
                self.folder_name_var.get(),
            )
            dest = next_available_config_dir(
                self.save_in_var.get(),
                self.folder_name_var.get(),
            )
        except ValueError as exc:
            messagebox.showerror("Custom config", str(exc), parent=self)
            return

        if dest != requested:
            create_new = messagebox.askyesno(
                "Folder already exists",
                f"A folder named {requested.name} already exists in:\n"
                f"{requested.parent}\n\n"
                f"Create a new folder named {dest.name} instead?\n\n"
                "Existing files will not be changed.",
                parent=self,
            )
            if not create_new:
                return

        try:
            result = write_rp_starter_folder(dest, settings, overwrite=False)
        except (OSError, ValueError, FileExistsError) as exc:
            messagebox.showerror(
                "Could not save custom config",
                str(exc),
                parent=self,
            )
            return

        self._on_saved(result)
        self.destroy()


def main(argv: list[str] | None = None) -> int:
    """Create the root window and run the Tk event loop."""
    import argparse

    from metabwatch import get_version

    parser = argparse.ArgumentParser(description="MetabWatch GUI")
    parser.add_argument(
        "--config",
        metavar="PATH",
        default=None,
        help="Pre-select Custom JSON mode with this pipeline config file",
    )
    parser.add_argument(
        "--no-log-timestamps",
        action="store_true",
        help="Do not prefix Log panel lines with the time",
    )
    args = parser.parse_args(argv)

    version = get_version()
    root = tk.Tk()
    root.title(f"MetabWatch {version}")
    root.minsize(720, 720)
    root.geometry("820x860")

    # Prefer native-ish ttk theme when available
    try:
        style = ttk.Style(root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        elif "clam" in style.theme_names():
            style.theme_use("clam")
    except tk.TclError:
        pass

    try:
        MetabWatchApp(
            root,
            config_path=args.config,
            log_timestamps=not args.no_log_timestamps,
        )
    except Exception as exc:  # pragma: no cover - UI error path
        messagebox.showerror(
            "MetabWatch failed to start",
            f"Could not open the MetabWatch window.\n\n{exc}\n\n"
            "If this is a frozen Windows build, ensure Visual C++ "
            "redistributables are installed and try again from a console "
            "to see full errors.",
        )
        return 1
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
