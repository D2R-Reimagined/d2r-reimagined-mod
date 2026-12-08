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

    def test_calc_and_duration_aliases_are_followed(self):
        for alias, fields in (
            ('clc3', {'calc3': 'blvl/5'}),
            ('len', {'auralencalc': 'clc2', 'calc2': 'par7+blvl*par8'}),
            ('ast1', {'aurastatcalc1': 'clc1', 'calc1': 'blvl'}),
        ):
            with self.subTest(alias=alias):
                self.assertEqual(1, len(self.audit(skill(**fields), description(desccalca1=alias))))

    def test_alias_cycles_terminate_and_other_dependencies_are_checked(self):
        player = skill(calc1='clc2', calc2='clc1+pst1', passivecalc1='blvl')
        self.assertEqual(1, len(self.audit(player, description(desccalca1='clc1'))))

    def test_shared_sum_minus_own_is_safe_but_guarding_only_subtraction_is_not(self):
        shared = skill(name='Shared Sum', description='shared',
                       calc5="skill('New Skill'.blvl)+skill('Other Skill'.blvl)")
        for subtraction, expected in (
            ('blvl', 0),
            ("(blvl+((lvl>skill('New Skill'.lvl))?1:0))", 1),
        ):
            player = skill(aurastatcalc1="(skill('Shared Sum'.clc5)-" + subtraction + ')*7')
            findings = audit_records([player, shared], [description(desccalca1='ast1')])
            self.assertEqual(expected, len(findings))

    def test_inline_sum_minus_own_is_safe(self):
        formula = "(skill('New Skill'.blvl)+skill('Other Skill'.blvl)-blvl)*par8"
        self.assertEqual([], self.audit(skill(calc1=formula), description(desccalca1='clc1')))

    def test_shared_sum_requires_exactly_one_unit_weight_self_term(self):
        for source in (
            "skill('Other Skill'.blvl)",
            "skill('New Skill'.blvl)*2",
            "skill('New Skill'.blvl)+skill('New Skill'.blvl)",
            "min(skill('New Skill'.blvl),10)",
        ):
            shared = skill(name='Shared Sum', calc5=source)
            player = skill(calc1="skill('Shared Sum'.clc5)-blvl")
            findings = audit_records([player, shared], [description(desccalca1='clc1')])
            self.assertTrue(any(f[0] == 'New Skill' for f in findings), source)

    def test_original_druid_aliases_are_safe_against_real_gameplay_rows(self):
        skills = records(SKILLS_PATH)
        by_name = {r['fields']['skill']: r for r in skills}
        for name, formula in (
            ('Cyclone Armor', 'ast1/256'),
            ('Summon Grizzly', 'pnma*(100+pst3)/100'),
            ('Summon Grizzly', 'pnma*(100+pst3)/100*160/128'),
        ):
            row = by_name[name]['fields']
            tooltip = description(name=row['skilldesc'], desccalca1=formula)
            findings = audit_records(skills, [tooltip])
            self.assertEqual([], [f for f in findings if f[0] == name], name)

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
