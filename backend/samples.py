"""Fictional architectural package. All dimensions and IDs are visible."""

import io
import random

from reportlab.pdfgen.canvas import Canvas

W, H = 760, 560


def package(seed=42, case="demo"):
    rng = random.Random(seed)
    x = rng.randint(245, 315)
    y = rng.randint(235, 265)
    rooms = ["Reading room", "Workshop", "Archive", "Reception", "Studio", "Office"]
    rng.shuffle(rooms)

    def issue(new):
        varied = new and case != "identical"
        demo = varied and case == "demo"
        rev = "B" if varied and case != "same_rev" else "A"
        changed = demo or (
            varied and case in ("width", "same_rev", "units", "consistent")
        )
        add = demo or (varied and case == "add")
        shift = varied and case in ("demo", "transform", "translate", "bad")
        size = 1.012 if shift and case != "translate" else 1
        angle = 1.6 if shift and case != "translate" else 0
        blob = io.BytesIO()
        c = Canvas(blob, pagesize=(W, H), invariant=1)

        def box(left, top, width, height, fill=None, weight=1, stroke="#22363D"):
            c.setLineWidth(weight)
            c.setStrokeColor(stroke)
            if fill:
                c.setFillColor(fill)
            c.rect(left, H - top - height, width, height, fill=int(bool(fill)))

        def line(a, b, d, e, weight=1, color="#22363D"):
            c.setStrokeColor(color)
            c.setLineWidth(weight)
            c.line(a, H - b, d, H - e)

        def text(a, b, value, font=10, bold=False, color="#22363D"):
            c.setFont("Helvetica-Bold" if bold else "Helvetica", font)
            c.setFillColor(color)
            c.drawString(a, H - b, value)

        def frame(sheet, title, role="PLAN"):
            box(20, 20, 720, 520)
            line(20, 474, 740, 474, 1.4)
            for a in [307, 482, 650]:
                line(a, 474, a, 540)
            text(34, 495, "HARBOUR   /   MUNICIPAL WORKS", 9, True, "#12665D")
            text(34, 521, title, 16, True)
            text(322, 495, "DOCUMENT   /   " + role, 9, True)
            text(322, 521, f"RG-{seed:03}     ISSUE  {rev}", 12)
            text(496, 496, "SHEET " + sheet, 14, True)
            text(496, 520, "FOR REVIEW ONLY", 9)
            text(668, 512, "REV " + rev, 15, True)

        def plan(sheet, heading, main):
            frame(sheet, heading)
            c.saveState()
            if shift:
                c.translate(8, -4)
                c.translate(W / 2, H / 2)
                c.rotate(angle)
                c.scale(size, size)
                c.translate(-W / 2, -H / 2)
            if not (varied and case == "bad" and main):
                for px in [52, 708]:
                    for py in [50, 440]:
                        box(px - 4, py - 4, 8, 8, "#173D41")
            for i, px in enumerate([100, x, 455, 658]):
                c.setDash(4, 4)
                line(px, 68, px, 420, 0.45, "#87939A")
                c.setDash()
                c.circle(px, H - 55, 10)
                text(px - 3, 58, "ABCD"[i], 9, True)
            for i, py in enumerate([100, y, 388]):
                line(66, py, 685, py, 0.45, "#9FAAAE")
                c.circle(52, H - py, 10)
                text(49, py + 3, str(i + 1), 9, True)
            box(100, 100, 558, 288, None, 6)
            line(100, y, 658, y, 4)
            for a in [x, 455]:
                line(a, 100, a, 388, 4)
            for i, (a, b) in enumerate([(100, x), (x, 455), (455, 658)]):
                for j, py in enumerate([151, 343]):
                    text(
                        (a + b) / 2 - 36,
                        py,
                        rooms[i + 3 * j].upper(),
                        10,
                        True,
                        "#54676C",
                    )
                    text(
                        (a + b) / 2 - 36,
                        py + 16,
                        ("0" if main else "1") + f".0{i + 3 * j + 1}",
                        9,
                    )
                line(a, 80, b, 80, 0.6)
                for px in (a, b):
                    line(px - 3, 83, px + 3, 77, 0.8)
                text((a + b) / 2 - 12, 76, str((b - a) * 25), 9)
                for wall in (100, 388):
                    line(a + 38, wall, b - 38, wall, 5, "#FFFFFF")
                    for offset in (-2, 0, 2):
                        line(a + 38, wall + offset, b - 38, wall + offset, 0.7)
            prefix = "0" if main else "1"

            def door(n, px, width):
                dw = width / 25
                line(px, y, px + dw, y, 5, "#ffffff")
                box(px, y - dw, dw, dw, None, 0.35, "#B5C1C1")
                line(px, y, px, y - dw, 1.6)
                c.setLineWidth(0.8)
                c.arc(px - dw, H - y - dw, px + dw, H - y + dw, 0, 90)
                tag = "T2" if varied and main and n == 2 and case == "tag" else "T1"
                dy = 10 if varied and main and case == "annotation" and n == 2 else 0
                text(
                    px - 4,
                    y + 18 + dy,
                    f"D{prefix}{n} {width} mm {tag}",
                    10,
                    True,
                    "#095C59",
                )

            if not (main and varied and case == "delete"):
                door(1, 140, 900)
            door(
                2,
                x + 28 + (32 if main and varied and case == "move" else 0),
                1050 if main and changed else 900,
            )
            if main and add:
                door(3, 535, 850)
            if main and varied and case == "duplicate":
                door(2, 535, 850)
            for i, a in enumerate((x, 455)):
                width = 22 if varied and main and i == 1 and case == "column" else 14
                box(a - 7, y - 7, width, 14, "#22363D")
                text(a - 20, y - 17, f"C{prefix}{i + 1}", 9, True)
            text(100, 430, "REF A-601    /    OPENING SCHEDULE", 10, True)
            text(100, 451, "REF A-909" if main and demo else "DIMENSIONS IN MM", 9)
            if not (varied and case == "scale"):
                line(471, 427, 551, 427, 2)
                for px in (471, 551):
                    line(px, 423, px, 431)
                text(470, 445, "CAL 2000 mm", 9)
            text(639, 439, "N", 10, True)
            line(642, 425, 642, 400, 1.5)
            line(642, 400, 638, 411)
            line(642, 400, 646, 411)
            c.restoreState()
            c.showPage()

        plan(
            "A-102" if varied and case == "renumber" else "A-101",
            "Ground floor plan",
            True,
        )
        if not (varied and case == "remove_sheet"):
            plan("A-201", "Upper floor plan", False)
        if demo or (varied and case == "duplicate_sheet"):
            for i in range(2):
                frame("A-801", "Detail register", "DETAIL")
                text(66, 100, "DETAIL INDEX   /   " + str(i + 1), 14, True)
                c.showPage()
        if varied and case == "insert_sheet":
            frame("A-501", "Level details", "DETAIL")
            c.showPage()
        frame("S-100", "Opening requirements", "SPEC")
        text(54, 74, "01   /   OPENINGS", 21, True)
        text(
            54,
            122,
            "CLAUSE 08.1 D02 FIRE 60 min" if demo else "CLAUSE 08.1 D02 FIRE 30 min",
            14,
        )
        text(54, 165, "CLAUSE 08.2 Provide factory finished frames.", 14)
        c.showPage()
        if demo or (varied and case == "addendum"):
            frame("AD-01", "Amendment one", "ADDENDUM")
            text(54, 74, "AMENDMENT   /   OPENINGS", 21, True)
            text(54, 122, "AMEND 08.2 REF A-201 Provide powder coated frames.", 14)
            c.showPage()
        c.save()
        rows = [
            "id,width,unit,fire_min",
            "D01,900,mm,30",
            "D02,900,mm,30",
            "D11,900,mm,30",
            "D12,900,mm,30",
        ]
        if varied and case == "consistent":
            rows[2] = "D02,105,cm,30"
        if varied and case == "units":
            rows[2] = "D02,3,ft,30"
        return {"pdf": blob.getvalue(), "csv": ("\n".join(rows) + "\n").encode()}

    return issue(False), issue(True)
