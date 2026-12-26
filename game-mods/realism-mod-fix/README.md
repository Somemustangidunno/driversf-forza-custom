# RealismMod retry fix

`Common/UserLuaScripts/mo_mods.lua` (the RealismMod block) needs `vedit/model_<id>.lua` for each car. Added cars
have none, so `apply` failed and retried every frame (stats reload plus a full GC, thousands of log lines).
After the `[RealismMod] Failed applying` print, remember the vehicle instead of returning bare:

    self.appliedVehicle = vehicle
    self.appliedModel = modelID
