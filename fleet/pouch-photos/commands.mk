photo_quote = '$(subst ','"'"',$(1))'
.PHONY: photos photo-latest photo-thumbnail photo-capture upload-latest upload-thumbnail upload-capture photos-remote
photos: ## List Adelaine photo IDs over BLE; optional BEFORE=ID
	pouch-adelaine list $(if $(BEFORE),--before $(call photo_quote,$(BEFORE)))
photo-latest: ## Retrieve a full JPEG locally over BLE; optional ID=NUMBER
	pouch-adelaine latest $(if $(ID),--id $(call photo_quote,$(ID)))
photo-thumbnail: ## Retrieve a local BLE preview; optional ID=NUMBER
	pouch-adelaine thumbnail $(if $(ID),--id $(call photo_quote,$(ID)))
photo-capture: ## Capture once and retrieve its preview locally over BLE
	pouch-adelaine capture --thumbnail
upload-latest: ## Request LTE retrieval/upload of the latest original
	pouch-photos latest
upload-thumbnail: ## Request LTE retrieval/upload of a preview; optional ID=NUMBER
	pouch-photos thumbnail $(if $(ID),--id $(call photo_quote,$(ID)))
upload-capture: ## Request one capture and thumbnail upload over LTE
	pouch-photos capture --thumbnail
photos-remote: ## Request a catalog page through LTE; optional BEFORE=ID
	pouch-photos list $(if $(BEFORE),--before $(call photo_quote,$(BEFORE)))
