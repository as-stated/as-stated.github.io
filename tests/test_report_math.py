import json
from pathlib import Path
import unittest
from xml.etree import ElementTree as ET

import build
import mathml
import report_math


class NativeReportMathTests(unittest.TestCase):
    def test_exact_tex_fragments_render_every_formula_without_images(self):
        seen = set()
        total = 0
        for path in Path("content/published").glob("scholarly_report*/*/*.json"):
            fragment = json.loads(path.read_text(encoding="utf-8")).get("full_text_html", "")
            if not fragment:
                continue
            digest = build.sha256_bytes(fragment.encode("utf-8"))
            if digest not in report_math.REVIEWED and digest not in report_math.TRANSCRIPTIONS:
                continue
            seen.add(digest)
            with self.subTest(report=path.parent.name):
                rendered = build.render_fulltext_fragment(fragment)
                self.assertNotIn("<img", rendered)
                count = fragment.count("<img")
                self.assertEqual(rendered.count('<math display='), count)
                self.assertEqual(rendered.count('encoding="application/x-tex"'), count)
                self.assertEqual(rendered.count('<math display="block">'),
                                 fragment.count('<div class="math-display">') + fragment.count("<div class='math-display'>"))
                total += count
        self.assertEqual(seen, set(report_math.REVIEWED) | set(report_math.TRANSCRIPTIONS))
        self.assertEqual(total, 873)

    def test_acga_matrix_and_gradient_preserved(self):
        path = Path("content/published/scholarly_report_renditions/acga-optimality-certificate/v1.0.json")
        fragment = json.loads(path.read_text(encoding="utf-8"))["full_text_html"]
        rendered = build.render_fulltext_fragment(fragment)
        self.assertIn('<mtable><mtr><mtd><mn>1</mn></mtd><mtd><mn>0</mn></mtd></mtr>'
                      '<mtr><mtd><mn>0</mn></mtd><mtd><mn>2</mn></mtd></mtr></mtable>', rendered)
        self.assertIn(r'\nabla_U F=RV_0=0,\qquad \nabla_V F=R^\top U_0=0.', rendered)
        self.assertIn('<mfrac><mn>1</mn><mn>2</mn></mfrac>', rendered)
        self.assertIn(r'F(U,V)=1/2&lt;2', rendered)
        self.assertEqual(rendered.count('class="report-equation-scroll"'), 2)

    def test_plain_report_display_equations_are_rendered_from_pdf_review(self):
        seen = set()
        for path in Path("content/published").glob("scholarly_report*/*/*.json"):
            source = json.loads(path.read_text(encoding="utf-8")).get("full_text_html", "")
            digest = build.sha256_bytes(source.encode("utf-8"))
            if digest not in report_math.PLAIN_DISPLAY and digest not in report_math.PLAIN_PRE:
                continue
            seen.add(digest)
            rendered = build.render_fulltext_fragment(source)
            self.assertIn("<math display=", rendered, str(path))
            self.assertNotEqual(source, rendered)
            if path.parent.name == "exact-approaches-convex-adjustable-robust-optimization":
                self.assertIn(r"u^0=t", rendered)
                self.assertNotIn(r"u_0=t", rendered)
        self.assertEqual(seen, set(report_math.PLAIN_DISPLAY) | set(report_math.PLAIN_PRE))

    def test_unknown_fragments_and_strict_case_math_not_reinterpreted(self):
        fragment = '<span class="report-math-inline"><img alt="x" src="data:image/png;base64,AAAA"></span>'
        with self.assertRaisesRegex(mathml.MathError, "unreviewed report equation image"):
            report_math.render(fragment)
        with self.assertRaises(mathml.MathError):
            mathml.render(r"\(\begin{pmatrix}1&0\\0&2\end{pmatrix}\)", "case")


    def test_new_fulltext_supports_editable_tex_and_fails_closed(self):
        sample = '<span class="report-tex-inline">x_i&lt;1</span><div class="report-tex-display">\\frac{1}{2}</div>'
        rendered = build.render_fulltext_fragment(sample)
        self.assertEqual(rendered.count("<math display="), 2)
        self.assertIn("x_i&lt;1", rendered)
        self.assertIn('<mfrac>', rendered)
        with self.assertRaises(mathml.MathError):
            build.render_fulltext_fragment('<span class="report-tex-inline">\\unknown</span>')
        with self.assertRaises(mathml.MathError):
            build.render_fulltext_fragment('<div class="report-tex-inline">x</div>')
