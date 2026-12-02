"""MECH-004 LuaJIT tests using the shipped callback wrapper and hit predicate."""
from pathlib import Path
import unittest
from lupa.luajit21 import LuaRuntime

SCRIPT = Path(__file__).resolve().parents[1] / "gamedata/scripts/flx_vortex_collision_guard.script"


class VortexTests(unittest.TestCase):
    def setUp(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.lua.execute('''
        now, accepted, inside, alive = 1000, true, true, true
        callbacks, objects = {}, {}
        hit = {strike = 5, explosion = 6, wound = 7}
        clsid = {zone_mincer=10, zone_galantine=11, zone_mincer_s=12, zone_galant_s=13}
        actor = {id=function() return 0 end, alive=function() return alive end,
            position=function() return {x=0,y=0,z=0} end}
        other = {id=function() return 99 end}
        zone = {_id=20, _name="vortex", _class=12,
            id=function(self) return self._id end,
            name=function(self) return self._name end,
            clsid=function(self) return self._class end,
            inside=function(self, pos) return inside end}
        objects[20] = zone
        db = {actor=actor}
        level = {object_by_id=function(id) return objects[id] end}
        function time_global() return now end
        function RegisterScriptCallback(name,fn) callbacks[name]=fn end
        function CCustomZone_BeforeActivateCallback(z,o) return accepted end
        function collision() return {type=hit.strike, impulse=0, draftsman=actor, power=1} end
        ''')
        loader = self.lua.eval('''function(src)
            local env=setmetatable({}, {__index=_G})
            setfenv(assert(loadstring(src)),env)()
            return env
        end''')
        self.lua.globals().guard = loader(SCRIPT.read_text(encoding="utf-8"))
        self.lua.execute("guard.on_game_start()")

    def check(self, code):
        self.lua.execute(code)

    def test_inside_without_confirmed_contact_is_not_enough(self):
        self.check("assert(not guard.should_block_hit(collision()))")

    def test_accepted_contact_blocks_only_self_collision(self):
        self.check('''
        assert(CCustomZone_BeforeActivateCallback(zone, actor) == true)
        h=collision(); assert(guard.should_block_hit(h))
        flags={ret_value=true}; callbacks.actor_on_before_hit(h, 1, flags)
        assert(h.power==0 and flags.ret_value==false)
        ''')

    def test_zone_authored_damage_preserved_even_strike_zero_impulse(self):
        self.check('''
        CCustomZone_BeforeActivateCallback(zone, actor)
        h=collision(); h.draftsman=zone
        flags={ret_value=true}; callbacks.actor_on_before_hit(h, 1, flags)
        assert(h.power==1 and flags.ret_value==true)
        ''')

    def test_npc_monster_explosion_impulse_and_unknown_source_preserved(self):
        self.check('''
        CCustomZone_BeforeActivateCallback(zone, actor)
        h=collision(); h.draftsman=other; assert(not guard.should_block_hit(h))
        h=collision(); h.type=hit.explosion; assert(not guard.should_block_hit(h))
        h=collision(); h.type=hit.wound; assert(not guard.should_block_hit(h))
        h=collision(); h.impulse=0.01; assert(not guard.should_block_hit(h))
        h=collision(); h.draftsman=nil; assert(not guard.should_block_hit(h))
        ''')

    def test_leaving_shape_removes_protection_immediately(self):
        self.check('''
        CCustomZone_BeforeActivateCallback(zone, actor)
        inside=false
        assert(not guard.should_block_hit(collision()))
        ''')

    def test_recent_contact_ttl_and_clock_rollback(self):
        self.check('''
        CCustomZone_BeforeActivateCallback(zone, actor)
        now=1300; assert(guard.should_block_hit(collision()))
        now=1301; assert(not guard.should_block_hit(collision()))
        CCustomZone_BeforeActivateCallback(zone, actor)
        now=0; assert(not guard.should_block_hit(collision()))
        ''')

    def test_rejected_contact_revokes_previous_acceptance(self):
        self.check('''
        CCustomZone_BeforeActivateCallback(zone, actor)
        accepted=false
        assert(CCustomZone_BeforeActivateCallback(zone, actor)==false)
        assert(not guard.should_block_hit(collision()))
        ''')

    def test_non_actor_contacts_and_other_anomalies_do_not_qualify(self):
        self.check('''
        CCustomZone_BeforeActivateCallback(zone, other)
        assert(not guard.should_block_hit(collision()))
        zone._class=999 -- trampoline, burner, electro, radiation, etc.
        CCustomZone_BeforeActivateCallback(zone, actor)
        assert(not guard.should_block_hit(collision()))
        ''')

    def test_all_four_cmincer_registrations(self):
        self.check('''
        for class=10,13 do
            guard.clear(); zone._class=class
            CCustomZone_BeforeActivateCallback(zone,actor)
            assert(guard.should_block_hit(collision()))
        end
        ''')

    def test_reused_id_and_deleted_zone_fail_open(self):
        self.check('''
        CCustomZone_BeforeActivateCallback(zone, actor)
        zone._name="replacement"
        assert(not guard.should_block_hit(collision()))
        CCustomZone_BeforeActivateCallback(zone, actor)
        objects[20]=nil
        assert(not guard.should_block_hit(collision()))
        ''')

    def test_destroy_load_and_repeat_start(self):
        self.check('''
        wrapper=CCustomZone_BeforeActivateCallback
        guard.on_game_start(); assert(wrapper==CCustomZone_BeforeActivateCallback)
        CCustomZone_BeforeActivateCallback(zone, actor)
        callbacks.actor_on_net_destroy()
        assert(not guard.should_block_hit(collision()))
        CCustomZone_BeforeActivateCallback(zone, actor)
        callbacks.load_state({})
        assert(not guard.should_block_hit(collision()))
        ''')

    def test_absent_or_dead_actor_fail_open(self):
        self.check('''
        CCustomZone_BeforeActivateCallback(zone, actor)
        alive=false; assert(not guard.should_block_hit(collision()))
        db.actor=nil; assert(not guard.should_block_hit(collision()))
        ''')


if __name__ == "__main__":
    unittest.main(verbosity=2)
