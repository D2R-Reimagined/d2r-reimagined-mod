import unittest

from audit_skill_tooltip_hardpoints import (
    SKILLDESC_PATH,
    SKILLS_PATH,
    audit_records,
    records,
)


def skill(name="New Skill", charclass="war", description="new skill", **fields):
    return {
        "fields": {
            "skill": name,
            "charclass": charclass,
            "skilldesc": description,
            **fields,
        }
    }


def description(name="new skill", **fields):
    return {"fields": {"skilldesc": name, **fields}}


class TooltipHardPointAuditTests(unittest.TestCase):
    def audit(self, skill_fields, description_fields):
        return audit_records([skill_fields], [description_fields])

    def test_repository_player_skills_are_clean(self):
        self.assertEqual([], audit_records(records(SKILLS_PATH), records(SKILLDESC_PATH)))

    def test_new_player_skill_with_bare_hard_points_is_automatically_flagged(self):
        findings = self.audit(skill(), description(desccalca1="par1+blvl"))
        self.assertEqual(1, len(findings))
        self.assertEqual("New Skill", findings[0][0])
        self.assertEqual("direct hard-point reference", findings[0][3])

    def test_preview_guard_is_whitespace_tolerant(self):
        formula = "blvl + ((lvl > skill( 'New Skill' .lvl )) ? 1 : 0)"
        self.assertEqual([], self.audit(skill(), description(desccalca1=formula)))

    def test_explicit_self_references_allow_spaces_and_both_quote_styles(self):
        for reference in ("skill( 'New Skill' .blvl)", 'skill("New Skill".blvl)'):
            with self.subTest(reference=reference):
                self.assertEqual(1, len(self.audit(skill(), description(desccalca1=reference))))
                corrected = reference + ' + ((lvl > skill("New Skill".lvl)) ? 1 : 0)'
                self.assertEqual([], self.audit(skill(), description(desccalca1=corrected)))

    def test_decorative_or_partial_guards_are_flagged(self):
        guard = "((lvl > skill('New Skill'.lvl)) ? 1 : 0)"
        for formula in (
            "blvl + ((lvl > skill('New Skill'.lvl)) ? 0 : 0)",
            "blvl + " + guard + " + blvl",
            "blvl * " + guard,
            "blvl + ((lvl > skill('Other Skill'.lvl)) ? 1 : 0)",
        ):
            with self.subTest(formula=formula):
                self.assertEqual(1, len(self.audit(skill(), description(desccalca1=formula))))

    def test_other_skill_synergy_is_not_advanced(self):
        self.assertEqual([], self.audit(skill(), description(
            desccalca1="skill( 'Other Skill' .blvl)*par1")))

    def test_guarded_direct_reference_does_not_hide_unsafe_nested_alias(self):
        player = skill(passivecalc1="blvl+((lvl>skill('New Skill'.lvl))?1:0)+pst2",
                       passivecalc2="blvl")
        findings = self.audit(player, description(desccalca1="pst1"))
        self.assertEqual(1, len(findings))
        self.assertIn("passivecalc2=blvl", findings[0][3])

    def test_all_playable_classes_including_warlock_are_scanned(self):
        for charclass in ("ama", "sor", "nec", "pal", "bar", "dru", "ass", "war"):
            with self.subTest(charclass=charclass):
                findings = self.audit(
                    skill(charclass=charclass),
                    description(desccalca1="blvl"),
                )
                self.assertEqual(1, len(findings))

    def test_monster_clone_reusing_player_description_is_ignored(self):
        monster = skill(name="Monster Clone", charclass="", description="shared")
        shared = description(name="shared", desccalca1="blvl")
        self.assertEqual([], self.audit(monster, shared))

    def test_nested_stat_alias_is_followed_to_hard_point_formula(self):
        player = skill(passivecalc1="par3+blvl", passivecalc2="pst1")
        tooltip = description(desccalca1="pst2")
        findings = self.audit(player, tooltip)
        self.assertEqual(1, len(findings))
        self.assertIn("passivecalc1=par3+blvl", findings[0][3])

    def test_split_hard_and_bonus_formula_is_flagged_due_to_integer_rounding(self):
        player = skill(passivecalc1="(blvl/par5)+((lvl-blvl)/par5)")
        tooltip = description(desccalca1="pst1")
        self.assertEqual(1, len(self.audit(player, tooltip)))


if __name__ == "__main__":
    unittest.main()
