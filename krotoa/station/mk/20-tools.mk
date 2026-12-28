# The catalog is parsed from these recipes. Only explicitly marked targets
# can be proposed by Qwen. Never put model text in make variables.
.PHONY: status power storage files read_file curl wget
status: setup     ## auto | system overview and uptime
power: setup      ## auto | battery charge and power
storage: setup    ## auto | free disk space
files: setup      ## auto | list workspace files
read_file: setup  ## review | read a workspace text file
curl: setup       ## review | display an HTTPS response
wget: setup       ## review | download HTTPS to a new workspace file
status power storage files read_file curl wget:
	@$(STATION) tool $@
