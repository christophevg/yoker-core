from clevis import configclass, get_config, get_cmd

@configclass(cmd="run")
class RunConfig:
  source: str = ""
  persist: bool = False

cmd = get_cmd()
if cmd == "run":
  config = get_config(RunConfig)
  print(config)
