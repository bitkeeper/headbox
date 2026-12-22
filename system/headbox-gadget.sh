#!/bin/sh

# SPDX-FileCopyrightText: 2026 bitkeeper <headbox@bitlab.nl>
# SPDX-License-Identifier: GPL-3.0-only

# Headbox USB gadget: the Pi as a USB Audio Class 2 sound card for a pc (USB OTG).
#
#   headbox-gadget.sh start      create the gadget and bind it to the USB device controller
#   headbox-gadget.sh stop       unbind and remove it
#   headbox-gadget.sh condition  the unit's ExecCondition: wait for a USB device controller,
#                                exit 1 without one, so the unit is skipped instead of failed
#
# Runs as root (headbox-gadget.service). Needs `dtoverlay=dwc2,dr_mode=peripheral` in
# /boot/firmware/config.txt, set by hand (docs/USB_OTG_PLAN.md, phase 1).
# The rates and the bit depth come from /etc/headbox/headbox.conf (HEADBOX_USB_RATES,
# HEADBOX_USB_BITS, phase 7), through the unit's EnvironmentFile; the defaults below without it.
# The capture side appears in ALSA as card UAC2Gadget (hw:UAC2Gadget).
#
# Attributes: https://www.kernel.org/doc/Documentation/ABI/testing/configfs-usb-gadget-uac2

set -eu

GADGET=/sys/kernel/config/usb_gadget/headbox
FUNCTION=functions/uac2.usb0
CONFIG=configs/c.1

# Linux Foundation, Multifunction Composite Gadget: a generic id, fine for own use. Windows caches
# the description per VID/PID/bcdDevice: bcd_device() derives it from the rates, the bit depth and
# the volume control, so a change in headbox.conf shows up as a new device. Raise BCD_DEVICE_BASE
# after changing the fixed attributes below or the defaults. 0x02: the volume control is on by
# default (phase 6); 0x03: its range -60..0 dB in 0.25 dB steps.
VENDOR_ID=0x1d6b
PRODUCT_ID=0x0104
BCD_DEVICE_BASE=0x03
MANUFACTURER=Bitlab
PRODUCT="Headbox Audio Device"

# the pc plays to the gadget (capture side): stereo, the rates the pc may choose and the bit depth
# from headbox.conf. The backend takes the capture format from the same HEADBOX_USB_BITS.
CAPTURE_CHANNEL_MASK=3
DEFAULT_RATES=44100,48000,88200,96000,176400,192000
DEFAULT_BITS=24
CAPTURE_RATES=${HEADBOX_USB_RATES:-$DEFAULT_RATES}
CAPTURE_BITS=${HEADBOX_USB_BITS:-$DEFAULT_BITS}
# the kernel's UAC_MAX_RATES: more rates in c_srate are refused
MAX_RATES=10
# async: the feedback endpoint CamillaDSP's rate adjust (pitch control) needs
CAPTURE_SYNC=async
# the pc's volume slider and mute (HEADBOX_USB_VOLUME, phase 6): yes, the gadget has a volume and
# mute control ("PCM Capture Volume" / "PCM Capture Switch"), the pc no longer scales in software
# and CamillaDSP's main fader follows them (link_volume_control, set by the backend); no, the pc
# keeps its own volume. Set by check_settings
DEFAULT_VOLUME=yes
CAPTURE_VOLUME=${HEADBOX_USB_VOLUME:-$DEFAULT_VOLUME}
# its range, in 1/256 dB (USB Audio Class 2): -60..0 dB, the range of headbox's volume knob, in
# 0.25 dB steps (the kernel's defaults: -100..0 dB in 1 dB steps). Windows maps its slider as
# 10 x log2(slider/100) dB: 50 % is -10 dB, 85..100 % only covers 2 dB, so fine steps matter at the
# top; below -60 dB is only the bottom ~2 % of the slider
CAPTURE_VOLUME_MIN=-15360
CAPTURE_VOLUME_MAX=0
CAPTURE_VOLUME_RES=64
# no recording direction: the pc shows no Headbox microphone
PLAYBACK_CHANNEL_MASK=0

log() {
    echo "headbox-gadget: $*" >&2
}

# HEADBOX_USB_BITS, HEADBOX_USB_RATES and HEADBOX_USB_VOLUME checked, as the backend checks them; sets
# CAPTURE_SAMPLE_SIZE and the volume and mute controls. Exits 1 with the reason, shown by
# `systemctl status headbox-gadget`; an invalid HEADBOX_USB_VOLUME gives yes, as in the backend
check_settings() {
    case "$(echo "$CAPTURE_VOLUME" | tr 'A-Z' 'a-z')" in
        yes|true|on|1) CAPTURE_VOLUME_PRESENT=1 ;;
        no|false|off|0) CAPTURE_VOLUME_PRESENT=0 ;;
        *) log "HEADBOX_USB_VOLUME=$CAPTURE_VOLUME in /etc/headbox/headbox.conf: use yes or no, using yes"
           CAPTURE_VOLUME_PRESENT=1 ;;
    esac
    CAPTURE_MUTE_PRESENT=$CAPTURE_VOLUME_PRESENT
    case "$CAPTURE_BITS" in
        16) CAPTURE_SAMPLE_SIZE=2 ;;
        24) CAPTURE_SAMPLE_SIZE=3 ;;
        32) CAPTURE_SAMPLE_SIZE=4 ;;
        *) log "HEADBOX_USB_BITS=$CAPTURE_BITS in /etc/headbox/headbox.conf: use 16, 24 or 32"; exit 1 ;;
    esac
    if ! echo "$CAPTURE_RATES" | grep -Eq '^[1-9][0-9]*(,[1-9][0-9]*)*$'; then
        log "HEADBOX_USB_RATES=$CAPTURE_RATES in /etc/headbox/headbox.conf: use rates separated by commas, e.g. $DEFAULT_RATES"
        exit 1
    fi
    count=$(echo "$CAPTURE_RATES" | tr ',' '\n' | wc -l)
    if [ "$count" -gt "$MAX_RATES" ]; then
        log "HEADBOX_USB_RATES in /etc/headbox/headbox.conf has $count rates, the kernel takes at most $MAX_RATES"
        exit 1
    fi
}

# bcdDevice: BCD_DEVICE_BASE, and in the low byte a checksum of the rates, the bit depth and the volume,
# relative to the defaults: 0x00 with the defaults, another value after a change in headbox.conf,
# so Windows reads the new description instead of its cached one
bcd_device() {
    current=$(printf '%s:%s:%s' "$CAPTURE_RATES" "$CAPTURE_BITS" "$CAPTURE_VOLUME_PRESENT" | cksum | cut -d' ' -f1)
    default=$(printf '%s:%s:%s' "$DEFAULT_RATES" "$DEFAULT_BITS" 1 | cksum | cut -d' ' -f1)
    printf '%s%02x\n' "$BCD_DEVICE_BASE" $(( ((current - default) % 256 + 256) % 256 ))
}

# a Pi without dtoverlay=dwc2,dr_mode=peripheral (or without USB OTG) has no controller: the unit is
# skipped, not failed. At boot the controller may come a little after the unit's turn: wait for it
CONTROLLER_WAIT_S=10
condition() {
    waited=0
    while [ -z "$(ls /sys/class/udc 2>/dev/null)" ]; do
        if [ "$waited" -ge "$CONTROLLER_WAIT_S" ]; then
            log "no USB device controller after ${CONTROLLER_WAIT_S} s (no dtoverlay=dwc2,dr_mode=peripheral in config.txt?): skipped"
            exit 1
        fi
        sleep 1
        waited=$((waited + 1))
    done
}

serial_number() {
    # the Pi's own serial number; a fixed one when the device tree has none
    if [ -r /sys/firmware/devicetree/base/serial-number ]; then
        tr -d '\000' < /sys/firmware/devicetree/base/serial-number
    else
        echo 0000000000000001
    fi
}

start() {
    if [ -d "$GADGET" ]; then
        log "already created"
        return 0
    fi
    check_settings

    udc=$(ls /sys/class/udc 2>/dev/null | head -n1)
    if [ -z "$udc" ]; then
        log "no USB device controller: is dtoverlay=dwc2,dr_mode=peripheral in config.txt?"
        return 1
    fi

    modprobe libcomposite

    # a failure halfway (set -e) leaves no half-made gadget behind, which the next start would skip
    trap 'log "failed, removing the partial gadget"; stop' EXIT
    mkdir "$GADGET"
    cd "$GADGET"

    echo "$VENDOR_ID" > idVendor
    echo "$PRODUCT_ID" > idProduct
    echo "$(bcd_device)" > bcdDevice
    echo 0x0200 > bcdUSB

    mkdir strings/0x409
    serial_number > strings/0x409/serialnumber
    echo "$MANUFACTURER" > strings/0x409/manufacturer
    echo "$PRODUCT" > strings/0x409/product

    mkdir "$CONFIG"
    mkdir "$CONFIG/strings/0x409"
    echo "$PRODUCT" > "$CONFIG/strings/0x409/configuration"

    mkdir "$FUNCTION"
    echo "$CAPTURE_CHANNEL_MASK" > "$FUNCTION/c_chmask"
    echo "$CAPTURE_RATES" > "$FUNCTION/c_srate"
    echo "$CAPTURE_SAMPLE_SIZE" > "$FUNCTION/c_ssize"
    echo "$CAPTURE_SYNC" > "$FUNCTION/c_sync"
    echo "$CAPTURE_MUTE_PRESENT" > "$FUNCTION/c_mute_present"
    echo "$CAPTURE_VOLUME_PRESENT" > "$FUNCTION/c_volume_present"
    if [ "$CAPTURE_VOLUME_PRESENT" = 1 ]; then
        echo "$CAPTURE_VOLUME_MIN" > "$FUNCTION/c_volume_min"
        echo "$CAPTURE_VOLUME_MAX" > "$FUNCTION/c_volume_max"
        echo "$CAPTURE_VOLUME_RES" > "$FUNCTION/c_volume_res"
    fi
    echo "$PLAYBACK_CHANNEL_MASK" > "$FUNCTION/p_chmask"
    echo "$PRODUCT" > "$FUNCTION/function_name"

    ln -s "$FUNCTION" "$CONFIG/"

    udevadm settle -t 5 || true
    echo "$udc" > UDC
    trap - EXIT
    log "bound to $udc: $CAPTURE_BITS bit, $CAPTURE_RATES Hz, volume control $CAPTURE_VOLUME_PRESENT, bcdDevice $(bcd_device)"
}

stop() {
    if [ ! -d "$GADGET" ]; then
        log "not created"
        return 0
    fi
    cd "$GADGET"

    # reverse order of start; configfs only removes empty folders with rmdir
    if [ -n "$(cat UDC 2>/dev/null)" ]; then
        echo "" > UDC
    fi
    rm -f "$CONFIG/$(basename "$FUNCTION")"
    [ -d "$CONFIG/strings/0x409" ] && rmdir "$CONFIG/strings/0x409"
    [ -d "$CONFIG" ] && rmdir "$CONFIG"
    [ -d "$FUNCTION" ] && rmdir "$FUNCTION"
    [ -d strings/0x409 ] && rmdir strings/0x409

    cd /
    rmdir "$GADGET"
    log "removed"
}

case "${1:-}" in
    start) start ;;
    stop) stop ;;
    restart) stop; start ;;
    condition) condition ;;
    *) echo "usage: $0 start|stop|restart|condition" >&2; exit 2 ;;
esac
