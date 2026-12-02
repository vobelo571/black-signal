from pathlib import Path
from lupa.luajit21 import LuaRuntime
s = (Path(__file__).parents[1] / "gamedata/scripts/perk_based_artefacts.script").read_text(encoding="utf-8")
lua = LuaRuntime()
lua.execute('''flx_artefact_rest = {is_suspended=function() return paused end}
db={actor={}}; artefacts={af_lucifer={}, af_compass={}}; count={}
function trace() end
handlers={af_lucifer=function() count.lucifer=(count.lucifer or 0)+1 end,
 af_compass=function() count.compass=(count.compass or 0)+1 end}
''')
a=s.index('process_artefacts = function('); b=s.index('-- Refreshing state',a)
lua.execute(s[a:b])
lua.execute('''paused=true; process_artefacts(handlers)
assert(count.lucifer==1 and count.compass==nil)
paused=false; process_artefacts(handlers)
assert(count.lucifer==2 and count.compass==1)
''')
line=next(x.strip() for x in s.splitlines() if 'local adjust_condition = max(0,' in x)
lua.execute('max=math.max; degradation_rate=0.001; saved_lucifer_time=100; lucifer_time=3700; time_elapsed=100; saved_time_elapsed=100')
lua.execute(line+'; assert(math.abs(adjust_condition-3.6)<0.000001)')
original=(Path(__file__).parents[2]/'G.A.M.M.A. Artefacts Reinvention/gamedata/scripts/perk_based_artefacts.script').read_text(encoding='utf-8-sig')
# The low-charge penalties/death block must remain byte-for-byte unchanged.
a=original.index('\t\tif condition > 0.5 then', original.index('local health_boost = 0.001'))
b=original.index('\t\tlocal degradation_rate = _self:get_degradation_rate()',a)
assert original[a:b] in s
print('PASS: Lucifer exception, normal processing, full skipped-time drain, unchanged low-charge consequences')
