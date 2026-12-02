"""LuaJIT tests with engine-owned INI shared across freshly created Lua VMs."""
from pathlib import Path
import unittest
from lupa.luajit21 import LuaRuntime

SCRIPT = (Path(__file__).resolve().parents[1] / 'gamedata/scripts/flx_transition_guard.script').read_text()
MOCKS = '''
now, continual, frame, precache, paused = 1000, 100000, 10, 0, false
current_level, target_level = 1, 1
local ini = {}
function ini:section_exist() return get_ticket() ~= nil end
function ini:line_exist() return get_ticket() ~= nil end
function ini:r_string() return get_ticket() end
function ini:set_readonly(value) set_readonly(value) end
function ini:remove_line() set_ticket(nil) end
function ini:w_string(s, k, v) set_ticket(v) end
function system_ini() return ini end
function device()
 return {precache_frame=precache, frame=frame,
  time_continual=function() return continual end,
  is_paused=function() return paused end}
end
function time_global() return now end
function alife()
 return {level_id=function() return current_level end,
  actor=function() return {m_game_vertex_id=123} end}
end
function game_graph()
 return {valid_vertex_id=function() return true end,
  vertex=function() return {level_id=function() return target_level end} end}
end
db = {actor={id=function() return 0 end, alive=function() return true end,
 active_item=function() return held_item end}}
npc = {id=function() return 1 end, stalker=true}
monster = {id=function() return 2 end, monster=true}
zone = {id=function() return 3 end}
function IsStalker(obj) return obj.stalker or false end
function IsMonster(obj) return obj.monster or false end
function IsMelee(obj) return obj.melee or false end
hit={fire_wound=1,wound=2,wound_2=3,strike=4,explosion=5,telepatic=6,
 radiation=7,burn=8,shock=9,chemical_burn=10}
shot = {power=1,type=hit.fire_wound,draftsman=npc}
function blocked() return should_block_hit(shot,0) end
calls,callbacks=0,{}
function CActor__BeforeHitCallback() calls=calls+1; return true end
function RegisterScriptCallback(name,fn) callbacks[name]=fn end
key_bindings={kWPN_FIRE=1,kWPN_ZOOM=2}
function dik_to_bind(key) return key end
'''


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.engine = {'ticket': None, 'readonly': True}

    def vm(self):
        lua = LuaRuntime(unpack_returned_tuples=True)
        g = lua.globals()
        g.get_ticket = lambda: self.engine['ticket']
        def write(value):
            assert not self.engine['readonly']
            self.engine['ticket'] = value
        g.set_ticket = write
        g.set_readonly = lambda value: self.engine.__setitem__('readonly', value)
        lua.execute(MOCKS)
        lua.execute(SCRIPT)
        lua.execute('on_game_start()')
        return lua

    def ticket(self):
        src = self.vm()
        src.execute('target_level=2; saved={}; save_state(saved)')
        ticket = src.eval('saved.flx_transition_guard_ticket')
        self.assertTrue(ticket)
        self.assertEqual(ticket, self.engine['ticket'])
        self.assertTrue(self.engine['readonly'])
        return src, ticket

    def arrive(self, ticket):
        dst = self.vm()  # real engine recreates Lua while keeping pSettings
        dst.globals().saved_ticket = ticket
        dst.execute('current_level=2; target_level=2; precache=10; '
                    'load_state({flx_transition_guard_ticket=saved_ticket}); actor_on_first_update()')
        return dst

    def protected(self):
        _, ticket = self.ticket()
        dst = self.arrive(ticket)
        dst.execute('precache=0; actor_on_update()')
        self.assertTrue(dst.eval('blocked()'))
        return dst

    def test_transition_precache_and_exact_duration(self):
        src, ticket = self.ticket()
        src.execute('actor_on_update(); frame=11; actor_on_update()')
        self.assertEqual(ticket, self.engine['ticket'])
        dst = self.arrive(ticket)
        self.assertIsNone(self.engine['ticket'])
        self.assertFalse(dst.eval('blocked()'))
        dst.execute('now=100000; precache=0; actor_on_update()')
        self.assertTrue(dst.eval('blocked()'))
        dst.execute('now=102999')
        self.assertTrue(dst.eval('blocked()'))
        dst.execute('now=103000')
        self.assertFalse(dst.eval('blocked()'))

    def test_ordinary_save_load_and_in_level_teleport(self):
        src = self.vm()
        src.execute('saved={}; save_state(saved)')
        self.assertIsNone(src.eval('saved.flx_transition_guard_ticket'))
        dst = self.vm()
        dst.execute('load_state({}); actor_on_first_update(); actor_on_update()')
        self.assertFalse(dst.eval('blocked()'))

    def test_repeat_load_of_transition_autosave_cannot_rearm(self):
        _, ticket = self.ticket()
        dst = self.arrive(ticket)
        dst.execute('precache=0; actor_on_update()')
        self.assertTrue(dst.eval('blocked()'))
        reload = self.arrive(ticket)
        reload.execute('precache=0; actor_on_update()')
        self.assertFalse(reload.eval('blocked()'))

    def test_new_process_cannot_use_old_autosave(self):
        _, ticket = self.ticket()
        self.engine['ticket'] = None
        dst = self.arrive(ticket)
        dst.execute('precache=0; actor_on_update()')
        self.assertFalse(dst.eval('blocked()'))

    def test_new_game_discards_abandoned_ticket(self):
        self.ticket()
        fresh = self.vm()
        fresh.execute('actor_on_first_update(); actor_on_update()')
        self.assertFalse(fresh.eval('blocked()'))
        self.assertIsNone(self.engine['ticket'])

    def test_interrupted_source_simulation_discards_ticket(self):
        src, ticket = self.ticket()
        src.execute('frame=12; actor_on_update()')
        self.assertIsNone(self.engine['ticket'])
        dst = self.arrive(ticket)
        dst.execute('precache=0; actor_on_update()')
        self.assertFalse(dst.eval('blocked()'))

    def test_mismatched_load_consumes_ticket_and_cannot_retry(self):
        _, ticket = self.ticket()
        dst = self.arrive('wrong-save')
        self.assertIsNone(self.engine['ticket'])
        dst.execute('precache=0; actor_on_update()')
        self.assertFalse(dst.eval('blocked()'))
        retry = self.arrive(ticket)
        retry.execute('precache=0; actor_on_update()')
        self.assertFalse(retry.eval('blocked()'))

    def test_destination_mismatch_fails_closed(self):
        _, ticket = self.ticket()
        dst = self.vm()
        dst.globals().saved_ticket = ticket
        dst.execute('load_state({flx_transition_guard_ticket=saved_ticket}); actor_on_first_update(); actor_on_update()')
        self.assertFalse(dst.eval('blocked()'))

    def test_expired_and_backward_tickets_rejected(self):
        for clock in (99999, 400001):
            _, ticket = self.ticket()
            dst = self.vm()
            dst.globals().saved_ticket = ticket
            dst.globals().continual = clock
            dst.execute('current_level=2; load_state({flx_transition_guard_ticket=saved_ticket}); actor_on_update()')
            self.assertFalse(dst.eval('blocked()'))

    def test_damage_whitelist_and_attacker_attribution(self):
        dst = self.protected()
        dst.execute('''
        for _,who in ipairs({npc,monster}) do
          shot.draftsman=who
          for _,kind in ipairs({hit.fire_wound,hit.wound,hit.wound_2,hit.strike,hit.explosion,hit.telepatic}) do
            shot.type=kind; assert(blocked())
          end
        end
        for _,kind in ipairs({hit.radiation,hit.burn,hit.shock,hit.chemical_burn}) do
          shot.type=kind; assert(not blocked())
        end
        shot.type=hit.strike
        for _,who in ipairs({zone,db.actor}) do shot.draftsman=who; assert(not blocked()) end
        shot.draftsman=nil; assert(not blocked())
        shot.draftsman=npc; shot.power=0; assert(not blocked())
        ''')

    def test_early_wrapper_skips_direct_health_handlers(self):
        dst = self.protected()
        dst.execute('assert(CActor__BeforeHitCallback(db.actor,shot,0)==false); assert(calls==0); '
                    'shot.draftsman=zone; assert(CActor__BeforeHitCallback(db.actor,shot,0)==true); assert(calls==1)')

    def test_attack_events_cancel_before_and_during_window(self):
        for name in ('actor_on_weapon_before_fire', 'actor_on_weapon_fired'):
            dst = self.protected()
            dst.execute(f'callbacks.{name}(); assert(not blocked())')
        _, ticket = self.ticket()
        dst = self.arrive(ticket)
        dst.execute('on_key(1); precache=0; actor_on_update(); assert(not blocked())')

    def test_held_fire_and_secondary_melee_cancel_but_aim_does_not(self):
        dst = self.protected()
        dst.execute('held_item={}; on_key(2); assert(blocked()); callbacks.on_key_hold(1); assert(not blocked())')
        dst = self.protected()
        dst.execute('held_item={melee=true}; on_key(2); assert(not blocked())')

    def test_guard_is_not_saved_and_destruction_cancels(self):
        dst = self.protected()
        dst.execute('saved={}; save_state(saved); assert(saved.flx_transition_guard_ticket==nil); '
                    'assert(blocked()); actor_on_net_destroy(); assert(not blocked())')

    def test_paused_precache_completion_does_not_start_timer(self):
        _, ticket = self.ticket()
        dst = self.arrive(ticket)
        dst.execute('precache=0; paused=true; now=50000; actor_on_update(); assert(not blocked()); '
                    'paused=false; now=60000; actor_on_update(); assert(blocked())')

    def test_readonly_restored_on_write_exception(self):
        src = self.vm()
        src.globals().set_ticket = lambda value: (_ for _ in ()).throw(RuntimeError('simulated write error'))
        with self.assertRaises(Exception):
            src.execute('target_level=2; save_state({})')
        self.assertTrue(self.engine['readonly'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
