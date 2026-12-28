#!/usr/bin/env python3
"""
Rebuild the FCC pages of the wiki from the documentation of neon-fcc-firmware.

    python tools/sync_fcc.py --repo ../neon-fcc-firmware

The Markdown files of that repository are the source; the pages listed in PAGES are overwritten. Edit the texts there, not
here. Afterwards rebuild the static mirror with export_static.py. Only Python 3.8+ is needed.
"""
import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
BLOB = "https://github.com/DDex89/neon-fcc-firmware/blob/main/"
REPO = "[[https://github.com/DDex89/neon-fcc-firmware|neon-fcc-firmware]]"

# page: (difficulty, title, introduction, [Markdown files])
OPTIONS = "enhanced/*-option/README.md"      # stands for the descriptions of all options that the repository has at the moment
PAGES = {
    "fcc_overview": (4, "'95 Neon FCC: hardware and firmware overview",
        "The 1995 Neon engine controller (\"FCC\", 60-pin connector, Motorola 68HC11): what the program looks like inside, what every pin and every bit does. "
        "Companion pages: [[fcc_calibration|calibration]], [[fcc_editing|editing and your own files]], [[fcc_sci|diagnostics and OBD-II]], [[fcc_fault_codes|fault codes]], "
        "[[fcc_tuning_notes|engine control]], [[fcc_findings|errors and surprises of the original]].",
        ["docs/en/architecture.md", "docs/en/io_map.md", "docs/en/pcm_connector.md"]),
    "fcc_calibration": (4, "'95 Neon FCC: calibration",
        "Which programs and part numbers exist, how the calibration data is built, and what Mopar Performance changed. How to edit it: [[fcc_editing|editing and your own files]].",
        ["docs/en/code_bases.md", "docs/en/calibration_guide.md", "docs/en/mopar_changes.md"]),
    "fcc_editing": (3, "'95 Neon FCC: editing and your own files",
        "TunerPro definitions for all 17 known images, a tool that repairs slopes and checksum after editing, two programs that correct the fuel map from a recorded drive, two worked examples, and where there is room for new code. "
        "Getting the file into the controller: [[flash_an_fcc|flash an FCC]].",
        ["docs/en/tunerpro.md", "docs/en/fuel_map_logging.md", "edited/README.md", "docs/en/free_space.md"]),
    "fcc_sci": (4, "'95 Neon FCC: diagnostics and communication",
        "This complements [[sci_tech_info|SCI bus technical info]] with the FCC side: DRB commands, actuator tests, OBD-II monitors with their drive cycle, ISO 9141 / J1979, the companion chip and the CCD bus.",
        ["docs/en/diagnostics.md", "docs/en/obd_monitors.md", "docs/en/ccd_and_link.md"]),
    "fcc_fault_codes": (3, "'95 Neon FCC: fault codes",
        "Every fault the program can store, with flash code, OBD-II code and conditions. See also [[mask_err_codes|error code masking]] (SMEC/SBEC) and [[fcc_sci|diagnostics]].",
        ["docs/en/fault_codes.md"]),
    "fcc_tuning_notes": (5, "'95 Neon FCC: engine control and tuning notes",
        "What the firmware actually computes, table by table. The tables themselves: [[fcc_calibration|calibration]].",
        ["docs/en/engine_control.md"]),
    "fcc_findings": (4, "'95 Neon FCC: errors and surprises of the original firmware",
        "What was found while the original programs were taken apart and run in a simulator: things to know before you tune, swap or emulate this controller. Then two builds: one with the errors corrected, one that also computes faster, and the options on top of them, new functions that can be removed one by one.",
        ["docs/en/stock_findings.md", "enhanced/oem-bugfix/README.md", "enhanced/oem-fast/README.md", OPTIONS, "docs/en/all_options.md", "docs/en/bench_test.md", "docs/en/emulation_results.md"]),
}
IMAGES = {"crank_cam_scope_owner.jpg": "fcc_crank_cam_scope_owner.jpg", "crank_cam_reference_capture.jpg": "fcc_crank_cam_reference_capture.jpg",
          "crank_cam_sequence_chart.jpg": "fcc_crank_cam_sequence_chart.jpg"}
WHERE = {f: p for p, (_, _, _, fs) in PAGES.items() for f in fs}


def section_id(text):
    """Anchor that DokuWiki makes from a heading (deaccented, lower case, everything else becomes one underscore)."""
    s = re.sub(r"[`*]", "", text).lower().replace(":", "\x01").replace(".", "\x01")
    s = re.sub(r"[^a-z0-9\x01-]+", "_", s)
    s = re.sub(r"_*\x01_*", lambda m: "\x01", s)
    s = re.sub(r"[-_]*_[-_]*", "_", s).replace("\x01", "").strip("_-")
    return re.sub(r"^[0-9_-]+", "", s) or "section"


def github_id(text):
    return re.sub(r"[^\w\- ]", "", re.sub(r"[`*]", "", text).lower()).replace(" ", "-")


def plain(s):
    s = s.replace("((", "%%((%%").replace("{{", "%%{{%%").replace("<<", "%%<<%%")
    s = re.sub(r"(?<!:)//", "%%//%%", s)
    return s.replace("''", "%%''%%").replace("\\|", "%%|%%").replace("\\", "%%\\%%") if "\\" in s or "''" in s else s


def code(s):
    s = s.replace("\\|", "|")
    return "''%%" + s + "%%''" if re.search(r"[*/_\[\]{}<>|'(\\~^-]{1}", s) or "->" in s else "''" + s + "''"


class Converter:
    def __init__(self, repo):
        self.repo, self.ids = repo, {}
        for f in WHERE:
            m, seen = {}, {}
            for line in self.read(f).split("\n"):
                h = re.match(r"(#+) (.*)", line)
                if h:
                    m[github_id(h.group(2))] = section_id(h.group(2))
            self.ids[f] = m
        self.warn = []

    def read(self, f):
        return re.sub(r"<!--.*?-->", "", open(os.path.join(self.repo, f), encoding="utf-8").read(), flags=re.S)      # marks for the authors

    def link(self, text, target, f):
        if re.match(r"[a-z]+://", target):
            return "[[%s|%s]]" % (target, text)
        path, _, anchor = target.partition("#")
        full = os.path.normpath(os.path.join(os.path.dirname(f), path)).replace(os.sep, "/") if path else f
        if full in WHERE:
            page = WHERE[full]
            a = self.ids[full].get(anchor) if anchor else section_id(re.match(r"# (.*)", self.read(full)).group(1))
            if anchor and not a:
                self.warn.append("%s: no heading for #%s in %s" % (f, anchor, full))
            return "[[%s%s|%s]]" % (page, "#" + a if a else "", text)
        if not os.path.exists(os.path.join(self.repo, full)):
            self.warn.append("%s: %s does not exist" % (f, full))
        return "[[%s%s%s|%s]]" % (BLOB, full, "#" + anchor if anchor else "", text)

    def inline(self, s, f):
        out, keep = "", []

        def hold(x):
            keep.append(x)
            return "\x00%d\x00" % (len(keep) - 1)
        s = re.sub(r"!\[([^\]]*)\]\(([^)]*)\)", lambda m: hold("{{:%s?600|%s}}" % (IMAGES[os.path.basename(m.group(2))], m.group(1))), s)
        s = re.sub(r"\[((?:[^\]\[`]|`[^`]*`)*)\]\(([^)\s]*)\)", lambda m: hold(self.link(re.sub(r"[`*]", "", m.group(1)), m.group(2), f)), s)
        s = re.sub(r"`([^`]*)`", lambda m: hold(code(m.group(1))), s)
        s = re.sub(r"https?://[^\s)|]+", lambda m: hold(m.group(0)), s)
        s = re.sub(r"\*\*(.+?)\*\*", lambda m: hold("**") + m.group(1) + hold("**"), s)
        s = re.sub(r"(?<![\w*])\*([^*\s][^*]*?)\*(?![\w*])", lambda m: hold("//") + m.group(1) + hold("//"), s)
        s = plain(s)
        while "\x00" in s:
            s = re.sub("\x00(\\d+)\x00", lambda m: keep[int(m.group(1))], s)
        return out + s

    def row(self, line, f, head):
        cells = re.split(r"(?<!\\)\|", line.strip().strip("|") if not line.strip().endswith("\\|") else line.strip()[1:])
        sep = "^" if head else "|"
        return sep + sep.join(" %s " % self.inline(c.strip(), f) if c.strip() else "  " for c in cells) + sep

    def convert(self, f):
        lines, out, i, fence = self.read(f).split("\n"), [], 0, False
        lines = [x for x in lines if "[Русская версия]" not in x and not x.startswith("<!--")]
        indents = []
        while i < len(lines):
            s = lines[i]
            if s.startswith("```"):
                out.append("</code>" if fence else "<code>"); fence = not fence; i += 1; continue
            if fence:
                out.append(s); i += 1; continue
            h = re.match(r"(#+) (.*)", s)
            if h:
                n = 6 - len(h.group(1)); eq = "=" * max(n, 2)
                out += ["%s %s %s" % (eq, re.sub(r"[`*]", "", h.group(2)), eq)]; indents = []; i += 1; continue
            if s.lstrip().startswith("|"):
                head = i + 1 < len(lines) and re.match(r"\s*\|[\s:|-]+\|\s*$", lines[i + 1]) is not None
                if out and out[-1] and not out[-1].startswith(("^", "|")):
                    out.append("")
                out.append(self.row(s, f, head)); i += 2 if head else 1; continue
            b = re.match(r"(\s*)([-*]|\d+\.) (.*)", s)
            if b:
                ind, text = len(b.group(1)), b.group(3); i += 1
                more = lambda k: k < len(lines) and lines[k].startswith(" ") and lines[k].strip() and not re.match(r"\s*([-*]|\d+\.) |\s*```|\s*\||#", lines[k])
                while more(i):
                    text += " " + lines[i].strip(); i += 1
                text = self.inline(text, f)
                while True:                                                   # code blocks and further paragraphs that belong to the item
                    k = i
                    while k < len(lines) and not lines[k].strip():
                        k += 1
                    if k < len(lines) and re.match(r"\s+```", lines[k]):
                        e = next(n for n in range(k + 1, len(lines)) if lines[n].strip() == "```")
                        cut = len(lines[k]) - len(lines[k].lstrip())
                        text += " <code>\n" + "\n".join(x[cut:] for x in lines[k + 1:e]) + "\n</code>"; i = e + 1
                    elif k > i and more(k):
                        part = []
                        while more(k):
                            part.append(lines[k].strip()); k += 1
                        text += (" " if text.endswith("</code>") else " \\\\ ") + self.inline(" ".join(part), f); i = k
                    else:
                        break
                while indents and indents[-1] > ind:
                    indents.pop()
                if not indents or indents[-1] < ind:
                    indents.append(ind)
                out.append("  " * len(indents) + ("* " if b.group(2) in "-*" else "- ") + text); continue
            if s.strip():
                para = [s.strip()]; i += 1
                while i < len(lines) and lines[i].strip() and not re.match(r"\s*([-*]|\d+\.) |```|\s*\||#", lines[i]):
                    para.append(lines[i].strip()); i += 1
                indents = []
                text = " ".join(para)
                out.append(("> " if text.startswith("> ") else "") + self.inline(text[2:] if text.startswith("> ") else text, f)); continue
            out.append(""); i += 1
            if i < len(lines) and not re.match(r"\s+\S", lines[i]):
                indents = []
        return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip("\n").replace("}} //", "}} \\\\ //")          # the caption goes below the picture


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--repo", required=True, help="checkout of neon-fcc-firmware")
    ap.add_argument("--wiki", default=os.path.join(HERE, "..", "wiki"))
    a = ap.parse_args()
    sys.path.insert(0, os.path.join(a.repo, "tools"))
    from options import options
    for page, (_, _, _, files) in PAGES.items():
        if OPTIONS in files:
            k = files.index(OPTIONS)
            files[k:k + 1] = [os.path.relpath(os.path.join(o["folder"], "README.md"), o["folder"] + "/../..").replace(os.sep, "/") for o in options(os.path.abspath(a.repo))]
            WHERE.pop(OPTIONS)
            WHERE.update({f: page for f in files})
    c = Converter(a.repo)
    for page, (level, title, intro, files) in PAGES.items():
        toc = "\n".join("  * [[#%s|%s]]" % (section_id(t), re.sub(r"[`*]", "", t)) for t in (re.match(r"# (.*)", c.read(f)).group(1) for f in files))
        text = "{{howhard>%d}}\n\n----\n====== %s ======\n----\n\n%s\n\nThis page is built from the documentation of %s, whose source assembles back into the original ROM images byte for byte. " \
               "**[code]** read in the program, **[sim]** seen in the simulator, **[inferred]** likely; nothing here has been confirmed on a real controller unless it says so.\n\n%s" % (level, title, intro, REPO, toc if len(files) > 1 else "")
        text = text.rstrip("\n") + "\n\n" + "\n\n----\n\n".join(c.convert(f) for f in files) + "\n"
        if page == "fcc_overview":
            text += "\n===== Cross-project research =====\n\nSee [[ecu_research_register|ECU research register]] for architecture-specific reports, versioned evidence and remaining verification gates.\n"
        path = os.path.join(a.wiki, "data", "pages", page + ".txt")
        old = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
        if old != text:
            open(path, "w", encoding="utf-8", newline="\n").write(text)
        print("%-18s %6d bytes %s" % (page, len(text.encode()), "changed" if old != text else "same"))
    for w in c.warn:
        print("warning:", w)


if __name__ == "__main__":
    main()
