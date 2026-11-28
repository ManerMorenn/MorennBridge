# SPDX-License-Identifier: GPL-3.0-or-later
import math
import os
import unittest

import bpy
from mathutils import Euler, Matrix

from tests import fixtures
from tests.test_export_anim import _animated_character
from tests.test_export_skeletal import _rigged_character


def _rotation(degrees):
    """Rotation matrix of an FBX ``Lcl Rotation`` (XYZ Euler, degrees): -180 and 180 compare equal."""
    return Euler([math.radians(v) for v in degrees], "XYZ").to_matrix()


def make_ue_style_file(tmp, name="SKM_Hero"):
    """Export a rig with X-along-bone axes, then disguise the file as an Unreal export."""
    rig, body = _rigged_character("Hero")
    done, _, report = fixtures.run_export([rig], tmp)
    assert report.ok, [str(e) for e in report.entries]
    tree = fixtures.addon_module("fbxpatch.tree")
    insp = fixtures.addon_module("fbxpatch.inspect")
    root, version = tree.load(done[0].path)
    # root bone typed 'Root' (model + attribute), like FFbxExporter::CreateSkeleton
    limbs = fixtures.fbx_models(root, b"LimbNode")
    limbs["root"].props[2] = b"Root"
    for kind, child, parent, _p, _e in insp.connections(root):
        if kind == b"OO" and parent == insp.object_id(limbs["root"]):
            attr = insp.object_by_id(root, child)
            if attr is not None and attr.id == b"NodeAttribute":
                attr.props[2] = b"Root"
    # creator header: not Blender
    header = root.find(b"FBXHeaderExtension")
    header.find(b"Creator").props[0] = b"FBX SDK/FBX Plugins version 2020.2"
    top = root.find(b"Creator")
    if top is not None:
        top.props[0] = b"FBX SDK/FBX Plugins version 2020.2"
    # drop our marker so the importer must rely on preferences
    gs = root.find(b"GlobalSettings").find(b"Properties70")
    gs.elems = [p for p in gs.elems if not (p.props and p.props[0].startswith(b"MorennBridge"))]
    out = os.path.join(tmp, f"{name}.fbx")
    tree.save(out, root, version)
    return out, rig, body


class ImportUETests(unittest.TestCase):
    def setUp(self):
        fixtures.fresh_scene(cm=True)
        self.tmp = fixtures.temp_dir()
        self.import_fbx = fixtures.addon_module("core.import_fbx")
        self.prefs = fixtures.addon_module("prefs").get_prefs()
        self.Report = fixtures.addon_module("core.log").Report

    def test_root_bone_restored_axes_converted_and_tidy(self):
        path, rig, body = make_ue_style_file(self.tmp)
        original = {b.name: (b.head_local.copy(), fixtures.bone_dir(b), b.length) for b in rig.data.bones}
        fixtures.fresh_scene(cm=True)
        report = self.Report()
        res = self.import_fbx.import_file(bpy.context, path, self.prefs, report)
        self.assertTrue(report.ok, [str(e) for e in report.entries])
        self.assertEqual(len(res.armatures), 1)
        arm = res.armatures[0]
        self.assertEqual(arm.name, "SKM_Hero")
        self.assertEqual({b.name for b in arm.data.bones}, {"root", "bone_01", "bone_02"})
        self.assertIsNone(arm.data.bones["root"].parent)
        self.assertEqual(arm.data.bones["bone_01"].parent.name, "root")
        # bones point to their children again (Blender Y along the chain, +Z in world)
        for name in ("root", "bone_01"):
            b = arm.data.bones[name]
            fixtures.assert_vec_close(self, fixtures.bone_dir(b), (0, 0, 1), places=4)
            fixtures.assert_vec_close(self, b.head_local, original[name][0], places=3)
            self.assertAlmostEqual(b.length, 30.0, places=3)
        self.assertAlmostEqual(arm.data.bones["bone_02"].length, 15.0, places=3)  # leaf = half of parent
        self.assertTrue(arm.data.morenn.axes_converted)
        self.assertEqual(arm.data.morenn.bone_primary, "X")
        self.assertEqual(arm.data.morenn.bone_secondary, "Y")
        meshes = [o for o in res.objects if o.type == "MESH"]
        self.assertEqual(len(meshes), 1)
        self.assertEqual(meshes[0].name, "SKM_Hero_Mesh")
        self.assertEqual(meshes[0].parent, arm)
        self.assertTrue(any(m.type == "ARMATURE" and m.object == arm for m in meshes[0].modifiers))
        self.assertEqual(
            {vg.name for vg in meshes[0].vertex_groups} & {"root", "bone_01", "bone_02"}, {"root", "bone_01", "bone_02"}
        )
        self.assertIn("Deform", [c.name for c in arm.data.collections])
        # rest pose is identical to the original rig: skinning deforms nothing
        for pb in arm.pose.bones:
            fixtures.assert_vec_close(self, pb.matrix_basis.translation, (0, 0, 0), places=4)
        self.assertFalse([o for o in bpy.data.objects if o.name.startswith("morenn_")])

    def test_blender_marker_round_trip_matrices(self):
        rig, body = _rigged_character("Hero")
        done, _, report = fixtures.run_export([rig], self.tmp)
        self.assertTrue(report.ok, [str(e) for e in report.entries])
        original = {b.name: b.matrix_local.copy() for b in rig.data.bones}
        verts = [body.matrix_world @ v.co for v in body.data.vertices]
        fixtures.fresh_scene(cm=True)
        res = self.import_fbx.import_file(bpy.context, done[0].path, self.prefs, self.Report())
        arm = res.armatures[0]
        for name, m in original.items():
            got = arm.data.bones[name].matrix_local
            for i in range(4):
                for j in range(4):
                    self.assertAlmostEqual(got[i][j], m[i][j], places=4, msg=f"{name} [{i}][{j}]")
        mesh = [o for o in res.objects if o.type == "MESH"][0]
        got_verts = sorted((mesh.matrix_world @ v.co).to_tuple(3) for v in mesh.data.vertices)
        self.assertEqual(got_verts, sorted(v.to_tuple(3) for v in verts))

    def test_take_end_wins_over_a_trailing_key(self):
        """Unreal writes one key past the end of an animation; the take's time span says where it ends."""
        rig, _body = _animated_character()
        settings = fixtures.export_settings(self.tmp)
        groups = fixtures.addon_module("core.classify").build_anim_groups(
            [rig], self.prefs, bpy.context.scene, source="ACTIVE_ACTION", destination=settings.destination_path
        )
        done, _ = fixtures.addon_module("core.export_fbx").export_groups(bpy.context, groups, settings, self.Report())
        tree, insp = fixtures.addon_module("fbxpatch.tree"), fixtures.addon_module("fbxpatch.inspect")
        root, version = tree.load(done[0].path)
        fixtures.addon_module("fbxpatch.patches").rename_anim_stack(root, "Unreal Take")
        stack = insp.anim_stacks(root)[0]
        ticks_per_frame = self.import_fbx.FBX_TICKS_PER_SECOND / bpy.context.scene.render.fps
        start = insp.prop_values(stack, b"LocalStart")[0] / ticks_per_frame
        stop = next(p for p in stack.find(b"Properties70").elems if p.props[0] == b"LocalStop")
        last_key = round(stop.props[4] / ticks_per_frame)
        stop.props[4] = round((last_key - 1) * ticks_per_frame)
        path = os.path.join(self.tmp, "A_Run.fbx")
        tree.save(path, root, version)
        fixtures.fresh_scene(cm=True)
        report = self.Report()
        action = self.import_fbx.import_file(bpy.context, path, self.prefs, report).actions[0]
        self.assertEqual(action.name, "A_Run")
        self.assertTrue(action.use_frame_range)
        self.assertEqual((action.frame_start, action.frame_end), (round(start, 3), last_key - 1))
        self.assertIn(f"to {last_key - 1:g} from the file", fixtures.report_text(report))
        fixtures.fresh_scene(cm=True)
        self.assertFalse(
            self.import_fbx.import_file(bpy.context, done[0].path, self.prefs, report).actions[0].use_frame_range
        )

    def test_rest_rotations_snap_to_the_bind_matrices(self):
        """Within the tolerance a bone takes the file's exact rotation; poses and keys of its children do not move."""
        bones = fixtures.addon_module("core.bones")
        rig, _body = _animated_character()
        scene = bpy.context.scene
        with bpy.context.temp_override(**fixtures.addon_module("compat").window_override()):
            bpy.context.view_layer.objects.active = rig
            bpy.ops.object.mode_set(mode="EDIT")
            for eb in rig.data.edit_bones:  # like Blender's FBX importer, which connects no bone
                eb.use_connect = False
            bpy.ops.object.mode_set(mode="OBJECT")

        def posed(frame):
            scene.frame_set(frame)
            bpy.context.view_layer.update()
            return {pb.name: pb.matrix.copy() for pb in rig.pose.bones}

        before = {frame: posed(frame) for frame in (1, 12, 24)}
        take = rig.animation_data.action
        other_take = take.copy()  # a second take of the same file, not assigned
        binds = {}
        for bone in rig.data.bones:
            m = rig.matrix_world @ bone.matrix_local
            turn = {"bone_01": 0.2, "bone_02": 5.0}.get(bone.name, 0.0)  # bone_02 is beyond the tolerance
            m = m @ Matrix.Rotation(math.radians(turn), 4, "Y")
            binds[bone.name] = tuple(m[r][c] for c in range(4) for r in range(4))
        with bpy.context.temp_override(**fixtures.addon_module("compat").window_override()):
            changed, worst = bones.snap_rest_to_bind(bpy.context, rig, binds, [take, other_take])
        self.assertEqual(changed, 1)
        self.assertAlmostEqual(worst, 0.2, places=3)
        want = (rig.matrix_world @ bones._fbx_matrix(binds["bone_01"])).to_3x3().normalized()
        got = rig.data.bones["bone_01"].matrix_local.to_3x3().normalized()
        self.assertLess(math.degrees(bones.rotation_angle(want.transposed() @ got)), 1e-3)
        for action in (take, other_take):
            rig.animation_data.action = action
            for frame, matrices in before.items():
                after = posed(frame)
                for name, m in matrices.items():
                    for i in range(4):
                        for j in range(4):
                            msg = f"{action.name}: {name} @ {frame}"
                            self.assertAlmostEqual(after[name][i][j], m[i][j], places=3, msg=msg)

    def test_rest_snap_leaves_bones_with_a_connected_child(self):
        """Turning a bone would move its connected child's head, which follows the tail."""
        bones = fixtures.addon_module("core.bones")
        rig, _body = _rigged_character("Hero", shape_key=False)
        with bpy.context.temp_override(**fixtures.addon_module("compat").window_override()):
            bpy.context.view_layer.objects.active = rig
            bpy.ops.object.mode_set(mode="EDIT")
            child = rig.data.edit_bones["bone_02"]
            child.head = child.parent.tail
            child.use_connect = True
            bpy.ops.object.mode_set(mode="OBJECT")
        rest = {b.name: b.matrix_local.copy() for b in rig.data.bones}
        binds = {}
        for bone in rig.data.bones:
            turn = {"bone_01": 0.2, "bone_02": 0.3}.get(bone.name, 0.0)
            m = rig.matrix_world @ bone.matrix_local @ Matrix.Rotation(math.radians(turn), 4, "X")
            binds[bone.name] = tuple(m[r][c] for c in range(4) for r in range(4))
        with bpy.context.temp_override(**fixtures.addon_module("compat").window_override()):
            changed, _worst = bones.snap_rest_to_bind(bpy.context, rig, binds)
        self.assertEqual(changed, 1)  # bone_02 only: bone_01 holds the connected bone_02
        after = rig.data.bones["bone_01"].matrix_local
        self.assertLess(
            math.degrees(bones.rotation_angle(rest["bone_01"].to_3x3().transposed() @ after.to_3x3())), 1e-4
        )
        self.assertLess((rig.data.bones["bone_02"].head_local - rest["bone_02"].translation).length, 1e-4)

    def test_skeletal_lods_from_unreal_become_lod_objects(self):
        """Unreal writes a skeletal mesh's LODs as skinned meshes under one LOD group, last LOD first in the scene."""
        rig, body = _rigged_character("Hero", shape_key=False)
        lods = {}
        for index in (2, 0, 1):
            mesh = body if index == 0 else body.copy()
            if index:
                mesh.data = body.data.copy()
                fixtures.link(mesh)
            mesh.name = f"SKM_Hero_LOD{index}"
            lods[index] = mesh
        info = self.import_fbx.ImportInfo(
            lod_groups=[("SKM_Hero_LodGroup", [f"SKM_Hero_LOD{i}" for i in range(3)])],
            lod_levels={f"SKM_Hero_LOD{i}": i for i in range(3)},
        )
        result = self.import_fbx.ImportResult("SKM_Hero.fbx", info, objects=[rig, *lods.values()], armatures=[rig])
        result.meshes = [lods[2], lods[0], lods[1]]
        report = self.Report()
        self.import_fbx._tidy(bpy.context, result, "SKM_Hero", report)
        self.assertEqual(lods[0].name, "SKM_Hero_Mesh")
        for index in (1, 2):
            self.assertEqual(lods[index].name, f"SKM_Hero_LOD{index}")
            self.assertEqual((lods[index].morenn.role, lods[index].morenn.lod_index), ("LOD", index))
            self.assertEqual(lods[index].morenn.lod_of, lods[0])
        self.assertIn("LOD1/2 kept as LOD objects", fixtures.report_text(report))
        done, _, export_report = fixtures.run_export([rig], self.tmp)
        self.assertTrue(export_report.ok, fixtures.report_text(export_report))
        groups = fixtures.addon_module("fbxpatch.patches").lod_groups(fixtures.fbx_load(done[0].path)[0])
        self.assertEqual(groups, [("SKM_Hero_LodGroup", ["SKM_Hero_LOD0", "SKM_Hero_LOD1", "SKM_Hero_LOD2"])])

    def test_metre_scene_rescales(self):
        path, rig, body = make_ue_style_file(self.tmp)
        fixtures.fresh_scene(cm=False)
        res = self.import_fbx.import_file(bpy.context, path, self.prefs, self.Report())
        arm = res.armatures[0]
        self.assertAlmostEqual(arm.data.bones["bone_01"].head_local.z, 0.30, places=4)
        mesh = [o for o in res.objects if o.type == "MESH"][0]
        zs = [(mesh.matrix_world @ v.co).z for v in mesh.data.vertices]
        self.assertAlmostEqual(max(zs) - min(zs), 0.90, places=4)


if __name__ == "__main__":
    unittest.main()


class ImportedStaticTests(unittest.TestCase):
    def setUp(self):
        fixtures.fresh_scene(cm=True)
        self.tmp = fixtures.temp_dir()
        self.import_fbx = fixtures.addon_module("core.import_fbx")
        self.prefs = fixtures.addon_module("prefs").get_prefs()
        self.Report = fixtures.addon_module("core.log").Report

    def import_file(self, path, **kwargs):
        fixtures.fresh_scene(cm=True)
        report = self.Report()
        result = self.import_fbx.import_file(bpy.context, path, self.prefs, report, **kwargs)
        self.assertTrue(report.ok, fixtures.report_text(report))
        return result

    def test_lod_group_becomes_a_lod_chain(self):
        crate = fixtures.make_cube("Crate", size=100.0)
        fixtures.make_cube("Crate_LOD1", size=90.0)
        done, _, _report = fixtures.run_export([crate], self.tmp, lod_mode="LODGROUP_NODES")
        self.import_file(done[0].path)
        self.assertEqual(sorted(o.name for o in bpy.data.objects), ["SM_Crate", "SM_Crate_LOD1"])
        base = bpy.data.objects["SM_Crate"]
        lod = bpy.data.objects["SM_Crate_LOD1"]
        self.assertEqual(base.type, "MESH")
        self.assertIsNone(lod.parent)
        self.assertEqual((lod.morenn.role, lod.morenn.lod_index, lod.morenn.lod_of), ("LOD", 1, base))

    def test_collision_mesh_is_attached_to_its_body(self):
        crate = fixtures.make_cube("Crate", size=100.0)
        fixtures.make_cube("UCX_Crate_01", size=100.0)
        done, _, _report = fixtures.run_export([crate], self.tmp)
        self.import_file(done[0].path)
        body = bpy.data.objects["SM_Crate"]
        collision = bpy.data.objects["UCX_SM_Crate_01"]
        self.assertEqual(collision.morenn.role, "COLLISION")
        self.assertEqual(collision.morenn.collision_type, "UCX")
        self.assertEqual(collision.morenn.collision_of, body)
        self.assertEqual(collision.parent, body)
        self.assertEqual(collision.display_type, "WIRE")

    def test_imported_static_mesh_exports_again_under_the_same_name(self):
        crate = fixtures.make_cube("Crate", size=100.0)
        fixtures.make_cube("UCX_Crate_01", size=100.0)
        done, _, _report = fixtures.run_export([crate], self.tmp)
        self.import_file(done[0].path)
        second, _, report = fixtures.run_export([bpy.data.objects["SM_Crate"]], fixtures.temp_dir())
        self.assertTrue(report.ok, fixtures.report_text(report))
        root, _ = fixtures.fbx_load(second[0].path)
        self.assertEqual(set(fixtures.fbx_models(root)), {"SM_Crate", "UCX_SM_Crate_01"})

    def test_socket_survives_import(self):
        crate = fixtures.make_cube("Crate", size=100.0)
        fixtures.make_empty("SOCKET_Lid", parent=crate)
        done, _, _report = fixtures.run_export([crate], self.tmp)
        result = self.import_file(done[0].path)
        self.assertIn("SOCKET_Lid", [o.name for o in result.objects])

    def test_tidy_off_keeps_helper_nodes(self):
        rig, _body = _rigged_character("Hero")
        done, _, _report = fixtures.run_export([rig], self.tmp)
        result = self.import_file(done[0].path, tidy=False)
        self.assertNotEqual(result.armatures[0].name, "SKM_Hero")

    def test_axis_conversion_off_keeps_raw_joints(self):
        rig, _body = _rigged_character("Hero")
        done, _, _report = fixtures.run_export([rig], self.tmp)
        result = self.import_file(done[0].path, convert_axes=False)
        self.assertFalse(result.armatures[0].data.morenn.axes_converted)

    def test_scene_units_rescale_everything_imported(self):
        crate = fixtures.make_cube("Crate", size=100.0)
        fixtures.make_empty("SOCKET_Lid", location=(0, 0, 50), parent=crate)
        done, _, _report = fixtures.run_export([crate], self.tmp)
        fixtures.fresh_scene(cm=False)
        report = self.Report()
        self.import_fbx.import_file(bpy.context, done[0].path, self.prefs, report)
        self.assertIn("not in centimetres", fixtures.report_text(report))
        self.assertAlmostEqual(max(v.co.x for v in bpy.data.objects["SM_Crate"].data.vertices), 0.5, places=4)
        self.assertAlmostEqual(bpy.data.objects["SOCKET_Lid"].location.z, 0.5, places=4)

    def test_unreal_take_is_renamed_after_the_file(self):
        action = bpy.data.actions.new("Unreal Take")
        result = self.import_fbx.ImportResult("x.fbx", self.import_fbx.ImportInfo(), actions=[action])
        report = self.Report()
        self.import_fbx._rename_actions(result, "A_Run", report)
        self.assertEqual(action.name, "A_Run")
        self.assertTrue(action.use_fake_user)

    def test_several_takes_keep_their_names(self):
        first, second = bpy.data.actions.new("Unreal Take"), bpy.data.actions.new("Take 001")
        result = self.import_fbx.ImportResult("x.fbx", self.import_fbx.ImportInfo(), actions=[first, second])
        self.import_fbx._rename_actions(result, "A_Run", self.Report())
        self.assertEqual({first.name, second.name}, {"A_Run_Unreal Take", "A_Run_Take 001"})


class MirroredChainTests(unittest.TestCase):
    """A chain whose middle bone points away from its child (the UE4/ALS mannequin right arm / left leg case)."""

    def setUp(self):
        fixtures.fresh_scene(cm=True)
        self.tmp = fixtures.temp_dir()
        self.import_fbx = fixtures.addon_module("core.import_fbx")
        self.bones = fixtures.addon_module("core.bones")
        self.prefs = fixtures.addon_module("prefs").get_prefs()
        self.Report = fixtures.addon_module("core.log").Report
        self.insp = fixtures.addon_module("fbxpatch.inspect")

    def _mirrored_rig(self):
        """root 0→30 up; bone_01 and bone_02 point DOWN toward their parents (X-toward-parent chain, as the
        right arm / left leg of the UE4 mannequin): bone_01 head (0,0,30), bone_02 head (0,0,60)."""
        compat = fixtures.addon_module("compat")
        arm = bpy.data.armatures.new("Mirror")
        rig = bpy.data.objects.new("Mirror", arm)
        fixtures.link(rig)
        bpy.context.view_layer.objects.active = rig
        with bpy.context.temp_override(
            active_object=rig, object=rig, selected_objects=[rig], **compat.window_override()
        ):
            bpy.ops.object.mode_set(mode="EDIT")
            root = arm.edit_bones.new("root")
            root.head, root.tail = (0, 0, 0), (0, 0, 30)
            b1 = arm.edit_bones.new("bone_01")
            b1.head, b1.tail = (0, 0, 30), (0, 0, 20)
            b1.parent = root
            b2 = arm.edit_bones.new("bone_02")
            b2.head, b2.tail = (0, 0, 60), (0, 0, 30)
            b2.parent = b1
            bpy.ops.object.mode_set(mode="OBJECT")
        body = fixtures.make_cube("Mirror_Body", size=20.0, location=(0, 0, 45))
        mod = body.modifiers.new("Armature", "ARMATURE")
        mod.object = rig
        body.parent = rig
        for name in ("root", "bone_01", "bone_02"):
            body.vertex_groups.new(name=name)
        for v in body.data.vertices:
            body.vertex_groups[v.index % 3].add([v.index], 1.0, "REPLACE")
        return rig, body

    def _bone_lcl(self, path):
        root, _ = fixtures.fbx_load(path)
        out = {}
        for name, model in fixtures.fbx_models(root, b"LimbNode").items():
            t = self.insp.prop_values(model, b"Lcl Translation") or [0.0, 0.0, 0.0]
            r = self.insp.prop_values(model, b"Lcl Rotation") or [0.0, 0.0, 0.0]
            out[name] = (tuple(round(v, 3) for v in t), tuple(round(v, 3) for v in r))
        return out

    def test_detection_conversion_and_exact_round_trip(self):
        rig, body = self._mirrored_rig()
        done, _, report = fixtures.run_export([rig], self.tmp)
        self.assertTrue(report.ok, [str(e) for e in report.entries])
        original_lcl = self._bone_lcl(done[0].path)
        # in the file, bone_02 sits on bone_01's -X axis (mirrored side), like upperarm_r in the mannequin
        self.assertAlmostEqual(original_lcl["bone_02"][0][0], -30.0, places=2)
        # disguise as an Unreal export (Root type, non-Blender creator, no marker)
        tree = fixtures.addon_module("fbxpatch.tree")
        root, version = tree.load(done[0].path)
        limbs = fixtures.fbx_models(root, b"LimbNode")
        limbs["root"].props[2] = b"Root"
        for kind, child, parent, _p, _e in self.insp.connections(root):
            if kind == b"OO" and parent == self.insp.object_id(limbs["root"]):
                attr = self.insp.object_by_id(root, child)
                if attr is not None and attr.id == b"NodeAttribute":
                    attr.props[2] = b"Root"
        root.find(b"FBXHeaderExtension").find(b"Creator").props[0] = b"FBX SDK/FBX Plugins version 2020.2"
        gs = root.find(b"GlobalSettings").find(b"Properties70")
        gs.elems = [p for p in gs.elems if not (p.props and p.props[0].startswith(b"MorennBridge"))]
        ue_path = os.path.join(self.tmp, "SKM_Mirror.fbx")
        tree.save(ue_path, root, version)

        fixtures.fresh_scene(cm=True)
        res = self.import_fbx.import_file(bpy.context, ue_path, self.prefs, self.Report())
        arm = res.armatures[0]
        b = arm.data.bones
        self.assertEqual(b["bone_01"].morenn.axis_primary, "-X")
        self.assertEqual(b["bone_02"].morenn.axis_primary, "-X")  # leaf inherits its parent's convention
        self.assertEqual(b["root"].morenn.axis_primary, "DEFAULT")
        for name in ("root", "bone_01", "bone_02"):
            fixtures.assert_vec_close(self, fixtures.bone_dir(b[name]), (0, 0, 1), places=4)
        fixtures.assert_vec_close(self, b["bone_01"].head_local, (0, 0, 30), places=3)
        self.assertAlmostEqual(b["bone_01"].length, 30.0, places=3)
        for pb in arm.pose.bones:
            fixtures.assert_vec_close(self, pb.matrix_basis.translation, (0, 0, 0), places=4)

        # exact round trip: re-export reproduces the Unreal-side bone transforms
        done2, _, report2 = fixtures.run_export([arm], self.tmp)
        self.assertTrue(report2.ok, [str(e) for e in report2.entries])
        again = self._bone_lcl(done2[0].path)
        for name in ("root", "bone_01", "bone_02"):
            fixtures.assert_vec_close(self, again[name][0], original_lcl[name][0], places=2)
            for row_again, row_original in zip(_rotation(again[name][1]), _rotation(original_lcl[name][1])):
                fixtures.assert_vec_close(self, row_again, row_original, places=4)
        root2, _ = fixtures.fbx_load(done2[0].path)
        patches = fixtures.addon_module("fbxpatch.patches")
        self.assertIn("bone_01:-X,Y", patches.get_globalsettings_string(root2, "MorennBridge|BoneAxesMap"))

        # our own file (with marker + map) imports back to the converted Blender layout
        fixtures.fresh_scene(cm=True)
        res3 = self.import_fbx.import_file(bpy.context, done2[0].path, self.prefs, self.Report())
        b3 = res3.armatures[0].data.bones
        fixtures.assert_vec_close(self, fixtures.bone_dir(b3["bone_01"]), (0, 0, 1), places=4)
        self.assertEqual(b3["bone_01"].morenn.axis_primary, "-X")

    def test_animation_round_trip_on_mirrored_bone(self):
        import math

        from mathutils import Quaternion

        rig, body = self._mirrored_rig()
        done, _, _ = fixtures.run_export([rig], self.tmp)
        fixtures.fresh_scene(cm=True)
        # import our file but pretend it is foreign so per-bone detection runs
        tree = fixtures.addon_module("fbxpatch.tree")
        root, version = tree.load(done[0].path)
        root.find(b"FBXHeaderExtension").find(b"Creator").props[0] = b"FBX SDK/FBX Plugins version 2020.2"
        gs = root.find(b"GlobalSettings").find(b"Properties70")
        gs.elems = [p for p in gs.elems if not (p.props and p.props[0].startswith(b"MorennBridge"))]
        ue_path = os.path.join(self.tmp, "SKM_Mirror2.fbx")
        tree.save(ue_path, root, version)
        res = self.import_fbx.import_file(bpy.context, ue_path, self.prefs, self.Report())
        arm = res.armatures[0]
        self.assertEqual(arm.data.bones["bone_01"].morenn.axis_primary, "-X")
        pb = arm.pose.bones["bone_01"]
        pb.rotation_mode = "QUATERNION"
        pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
        pb.keyframe_insert("rotation_quaternion", frame=1)
        pb.rotation_quaternion = Quaternion((0, 1, 0), math.radians(60))
        pb.keyframe_insert("rotation_quaternion", frame=5)
        arm.animation_data.action.name = "Wave"
        bpy.context.scene.frame_set(5)
        bpy.context.view_layer.update()
        expected = arm.pose.bones["bone_02"].matrix.copy()  # child's world pose follows the rotated parent
        classify = fixtures.addon_module("core.classify")
        export_fbx = fixtures.addon_module("core.export_fbx")
        settings = fixtures.export_settings(self.tmp)
        groups = classify.build_anim_groups(
            [arm], self.prefs, bpy.context.scene, source="ACTIVE_ACTION", destination=settings.destination_path
        )
        report = self.Report()
        done2, _ = export_fbx.export_groups(bpy.context, groups, settings, report)
        self.assertTrue(report.ok, [str(e) for e in report.entries])
        fixtures.fresh_scene(cm=True)
        res2 = self.import_fbx.import_file(bpy.context, done2[0].path, self.prefs, self.Report())
        arm2 = res2.armatures[0]
        bpy.context.scene.frame_set(5)
        bpy.context.view_layer.update()
        got = arm2.pose.bones["bone_02"].matrix
        for i in range(4):
            for j in range(4):
                self.assertAlmostEqual(got[i][j], expected[i][j], places=3, msg=f"[{i}][{j}]")
