import unittest
from ncap_p0.organization import CellProfile, CompetenceVector, ResourceProfile, GroupFormationConfig, Region, form_groups
from ncap_p0.adaptation import EnvironmentObservation, AdaptationController


def cell(i, domain, location):
    scores = {"vision": .1, "audio": .1, "logic": .1}
    scores[domain] = .8
    return CellProfile(f"cell-{i}", location, CompetenceVector(scores), ResourceProfile(.8,.8,.8,.8,.1), {domain})


class OrganizationTests(unittest.TestCase):
    def test_groups_cluster_by_domain_and_location(self):
        cells = [cell(i, "vision", "camera") for i in range(4)] + [cell(i+4, "audio", "microphone") for i in range(4)]
        groups = form_groups(cells, GroupFormationConfig(min_size=3, max_size=4, affinity_threshold=.50))
        domains = sorted(g.primary_domain for g in groups if len(g.member_ids) >= 3)
        self.assertEqual(domains, ["audio", "vision"])

    def test_isolated_cell_remains_forming(self):
        cells = [cell(1,"logic","node-a"), cell(2,"vision","node-b")]
        groups = form_groups(cells, GroupFormationConfig(affinity_threshold=.9))
        self.assertTrue(all(g.state == "FORMING" for g in groups))

    def test_region_validation(self):
        region = Region("region-vision", "organism-lab", ["group-001"], "vision", ["spatial"], {"vision":.8,"spatial":.4}, {"compute":.7}, {"camera":.9}, {"budget":.2}, {"availability":.9}, {"coordinators":[],"gateway_groups":["group-001"],"replication_factor":1}, "ACTIVE")
        region.validate()

    def test_adaptation_requires_evidence(self):
        cells=[cell(1,"logic","node")]
        ctl=AdaptationController()
        ctl.observe(EnvironmentObservation("w1", {"vision":.9}, {"compute":.8}, .9, 10))
        self.assertEqual(ctl.proposal(cells)["decision"], "HOLD")

    def test_adaptation_commit_is_bounded(self):
        cells=[cell(1,"logic","node")]
        ctl=AdaptationController()
        for i in range(5): ctl.observe(EnvironmentObservation(f"w{i}", {"vision":.9}, {"compute":.8}, .9, 10))
        proposal=ctl.proposal(cells)
        before=cells[0].competences.score("vision")
        result=ctl.apply(proposal,cells,.9)
        self.assertEqual(result["decision"], "COMMIT")
        self.assertLessEqual(cells[0].competences.score("vision")-before,.03+1e-9)


if __name__ == '__main__': unittest.main()

class RegionLifecycleTests(unittest.TestCase):
    @staticmethod
    def group(group_id, domain, location, secondary=None):
        competence = {"vision": .08, "audio": .08, "logic": .08, "spatial": .08}
        competence[domain] = .86
        if secondary:
            competence[secondary] = .48
        from ncap_p0.organization import Group
        return Group(group_id, [f"{group_id}-c1", f"{group_id}-c2", f"{group_id}-c3"], domain,
                     competence, {domain: 3}, [location], .82, .78, "ACTIVE")

    def test_regions_form_from_related_groups(self):
        from ncap_p0.organization import form_regions, RegionFormationConfig
        groups = [
            self.group("group-v1", "vision", "camera"),
            self.group("group-v2", "vision", "camera", "spatial"),
            self.group("group-a1", "audio", "microphone"),
            self.group("group-a2", "audio", "microphone"),
        ]
        regions = form_regions(groups, "organism-test", RegionFormationConfig(min_groups=2, max_groups=3, affinity_threshold=.58))
        active_domains = sorted(r.primary_domain for r in regions if r.state == "ACTIVE")
        self.assertEqual(active_domains, ["audio", "vision"])

    def test_single_group_region_is_candidate(self):
        from ncap_p0.organization import form_regions, RegionFormationConfig
        regions = form_regions([self.group("group-v1", "vision", "camera")], cfg=RegionFormationConfig(min_groups=2))
        self.assertEqual(regions[0].state, "CANDIDATE")

    def test_bimodal_region_splits(self):
        from ncap_p0.organization import build_region, split_region, RegionFormationConfig, RegionEvolutionConfig
        groups = [self.group("group-v1", "vision", "node"), self.group("group-v2", "vision", "node"),
                  self.group("group-a1", "audio", "node"), self.group("group-a2", "audio", "node")]
        idx = {g.group_id: g for g in groups}
        fcfg = RegionFormationConfig(min_groups=2)
        region = build_region("region-mixed", "organism-test", groups, fcfg)
        results, event = split_region(region, idx, fcfg, RegionEvolutionConfig(split_separation_threshold=.25))
        self.assertEqual(len(results), 2)
        self.assertEqual(event.event_type, "REGION_SPLIT")
        self.assertEqual(sorted(r.primary_domain for r in results), ["audio", "vision"])

    def test_cohesive_region_does_not_split(self):
        from ncap_p0.organization import build_region, split_region, RegionFormationConfig
        groups = [self.group(f"group-v{i}", "vision", "camera", "spatial") for i in range(4)]
        idx = {g.group_id: g for g in groups}
        region = build_region("region-vision", "organism-test", groups, RegionFormationConfig())
        results, event = split_region(region, idx)
        self.assertEqual(results, [region])
        self.assertIsNone(event)

    def test_similar_regions_merge(self):
        from ncap_p0.organization import build_region, merge_regions, RegionFormationConfig, RegionEvolutionConfig
        groups = [self.group("group-v1", "vision", "camera"), self.group("group-v2", "vision", "camera")]
        idx = {g.group_id: g for g in groups}
        cfg = RegionFormationConfig(min_groups=1)
        r1 = build_region("region-v1", "organism-test", [groups[0]], cfg)
        r2 = build_region("region-v2", "organism-test", [groups[1]], cfg)
        merged, events = merge_regions([r1, r2], idx, cfg, RegionEvolutionConfig(merge_affinity_threshold=.70))
        self.assertEqual(len(merged), 1)
        self.assertEqual(events[0].event_type, "REGION_MERGE")
        self.assertEqual(set(merged[0].group_ids), {"group-v1", "group-v2"})

    def test_dissimilar_regions_do_not_merge(self):
        from ncap_p0.organization import build_region, merge_regions, RegionFormationConfig
        groups = [self.group("group-v1", "vision", "camera"), self.group("group-a1", "audio", "microphone")]
        idx = {g.group_id: g for g in groups}
        cfg = RegionFormationConfig(min_groups=1)
        regions = [build_region("region-v", "organism-test", [groups[0]], cfg),
                   build_region("region-a", "organism-test", [groups[1]], cfg)]
        result, events = merge_regions(regions, idx, cfg)
        self.assertEqual(len(result), 2)
        self.assertEqual(events, [])
