# app_xvf3510_int_spi_boot_v4_2_0.bin

The firmware of the XMOS VocalFusion XVF3510 voice processor on the Mycroft
Mark II's SJ201 board: its microphones' echo cancelling, noise suppression
and beamforming. The kernel (leds-sj201-dkms) loads it into the XVF3510 at
every start.

- Made by: XMOS Ltd – XVF3510-INT Release v4.2.0 (2021-01-08),
  https://www.xmos.com/xvf3510. Copyright XMOS Ltd, all rights reserved.
  XMOS and VocalFusion are trademarks of XMOS Ltd.
- How it got here: Mycroft AI shipped it with the Mark II; OpenVoiceOS keeps
  it in ovos-buildroot
  (https://github.com/OpenVoiceOS/ovos-buildroot/tree/c67d7f0b7f2a3eff5faab96d6adf7495e9b48b93/buildroot-external/package/vocalfusion),
  and ovos-installer installs it on every Mark II from there. This image
  carries that same file, unchanged.
- sha256: cfde2ac5174c7682414fa91f918346a3c57d495e7f6ddbfcbec5c222629bbf5a

It is not covered by the image's Apache-2.0 licence, and it is only for the
XVF3510 on an SJ201 board. If you are XMOS and want it removed, open an issue
at https://github.com/emkay-voice/emkay-bootable/issues.
