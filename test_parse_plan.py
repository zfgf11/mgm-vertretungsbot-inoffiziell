import unittest
import parse_plan


SAMPLE_HTML = """
<div class="vplan-wrapper">
  <div class="date-header">14.12.2026 Montag</div>
  <table class="contenttable">
    <tr><th>Nachrichten zum Tag</th></tr>
    <tr><td>Keine Vertretungen</td></tr>
  </table>

  <div class="date-header">15.12.2026 Dienstag</div>
  <table class="contenttable">
    <tr>
      <th>Klasse(n)</th><th>Stunde</th><th>Fach</th><th>(Fach)</th>
      <th>Vertreter</th><th>(Lehrer)</th><th>Raum</th><th>Text</th>
    </tr>
    <tr>
      <td>Q13</td><td>1 - 2</td><td>Klausur</td><td>2D5</td>
      <td>---</td><td>Smi</td><td>---</td><td>Deutsch-Klausur in Raum 201</td>
    </tr>
    <tr>
      <td>Q13</td><td>3</td><td>2KU4</td><td>2KU4</td>
      <td>Mü</td><td>Ka</td><td>---</td><td>Vertretung</td>
    </tr>
    <tr>
      <td>Q13</td><td>4</td><td>---</td><td>2B2</td>
      <td>---</td><td>He</td><td>---</td><td></td>
    </tr>
    <tr>
      <td>Q13</td><td>5</td><td>2D50</td><td>2D50</td>
      <td>Mü</td><td>Ka</td><td>105</td><td></td>
    </tr>
  </table>
</div>
"""


class TestParsePlan(unittest.TestCase):
    def test_date_matching_klausur_and_course_boundaries(self):
        config = {
            "grade": "Q13",
            "my_courses": ["2D5", "2KU4", "2B2"],
            "include_grade_wide_announcements": True,
        }
        entries = parse_plan.parse_html(SAMPLE_HTML, config)
        self.assertEqual(len(entries), 3)
        self.assertTrue(all(e["date"] == "15.12.2026 Dienstag" for e in entries))

        self.assertFalse(entries[0]["entfall"])
        self.assertEqual(entries[0]["kurs"], "2D5")
        self.assertFalse(entries[1]["entfall"])
        self.assertTrue(entries[2]["entfall"])


if __name__ == "__main__":
    unittest.main()
