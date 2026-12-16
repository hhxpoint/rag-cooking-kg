import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from reasoning.substitute import recommend, substitute_in_recipe, MASTER  # noqa: E402
from reasoning.taboo import check_ingredients  # noqa: E402


class SubstituteTest(unittest.TestCase):
    def test_explicit_substitute_ranked_first(self):
        alts = recommend("五花肉")
        self.assertTrue(alts)
        self.assertEqual(alts[0]["name"], "瘦肉")
        self.assertTrue(alts[0]["explicit"])
        self.assertEqual(alts[0]["score"], 100)
        scores = [a["score"] for a in alts]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_allergy_penalty_filters_milk_group(self):
        alts = recommend("牛奶", user_allergies=["奶"])
        self.assertTrue(alts)
        for alt in alts:
            attr = MASTER.get(alt["name"])
            if attr and attr.get("allergen") == "奶":
                self.assertLess(alt["score"], 50, "奶类候选应被显著降分：%s" % alt)
        top = alts[0]
        self.assertNotEqual(MASTER.get(top["name"], {}).get("allergen"), "奶")

    def test_unknown_ingredient_returns_empty(self):
        self.assertEqual(recommend("不存在的食材XYZ"), [])

    def test_alias_resolved(self):
        via_alias = recommend("西红柿")
        direct = recommend("番茄")
        self.assertTrue(via_alias)
        self.assertEqual([a["name"] for a in via_alias], [a["name"] for a in direct])

    def test_substitute_in_recipe(self):
        out = substitute_in_recipe(["五花肉", "土豆", "食盐"], missing=["五花肉"])
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0]["original"], "五花肉")
        self.assertTrue(out[0]["alternatives"])


class TabooTest(unittest.TestCase):
    def test_no_warning_for_plain_combo(self):
        res = check_ingredients(["土豆", "胡萝卜"])
        self.assertEqual(res["risk_level"], "无")
        self.assertEqual(res["warnings"], [])

    def test_pregnant_crab_warning(self):
        res = check_ingredients(["螃蟹", "年糕", "姜"], profile={"people": ["孕妇"]})
        self.assertEqual(res["risk_level"], "中")
        self.assertTrue(any(w["type"] == "人群禁忌" for w in res["warnings"]))

    def test_incompatible_pair_high_risk(self):
        res = check_ingredients(["鸡蛋", "豆浆"])
        self.assertEqual(res["risk_level"], "高")
        self.assertTrue(any(w["type"] == "相克" for w in res["warnings"]))
        self.assertTrue(res["suggestions"])

    def test_allergy_high_risk_with_suggestion(self):
        res = check_ingredients(["牛奶", "鸡蛋"], profile={"allergies": ["奶"]})
        self.assertEqual(res["risk_level"], "高")
        self.assertTrue(any(w["type"] == "过敏源" for w in res["warnings"]))
        self.assertTrue(res["suggestions"])

    def test_avoid_list(self):
        res = check_ingredients(["番茄"], profile={"avoid": ["番茄"]})
        self.assertEqual(res["risk_level"], "高")
        self.assertTrue(any(w["type"] == "忌口食材" for w in res["warnings"]))

    def test_alias_and_unknown_ingredients(self):
        res = check_ingredients(["西红柿", "不存在的食材XYZ"])
        self.assertEqual(res["checked_ingredients"], ["番茄"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
