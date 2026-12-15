Samsung SM-T509 FDL resource folder
===================================

Current status:

  [x] sm_t509_fdl1-sign.bin      58,020 bytes
  [x] sm_t509_lk-fdl2-sign.bin   1,957,460 bytes
  [ ] sm_t509_bldr.v2.xml        still required
  [ ] sm_t509_bldr.v2.bin        still required

The two FDL loaders were copied from local SM-T509 device data on this
machine (SKPRO Data\Devices\Unisoc\SAMSUNG\SM-T509\fdl1-sign.bin and
fdl2-sign.bin) and renamed to the resource names expected by the tool.

SHA-256:
  F9EE46A9742838599849EA8A16C3360672F34EAA0CF7E3302AF6144A5C505C69  fdl1
  3C0B57E83D5292FDC888C279AB36D101A16AE8E325FAF8E35E291A453B02941C  fdl2

Max Tool does not download or generate these files. Supply the missing XML
descriptor and bldr.v2.bin from your original coree/t509_res archive or an
authorised source. Do not rename unrelated files to fill the gap.

This folder is inspected locally only. Max Tool never force-BROMs, sends an
FDL loader, erases userdata or writes a partition.
