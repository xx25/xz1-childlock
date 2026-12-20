/* Child lock: replacement for the start-up step that clears the mode-dial override (16 bytes available).
 * It does one aligned 32-bit store of LOCKED_MODE at OVR: override (u16) = LOCKED_MODE (iAUTO, locked),
 * SEQ (u8, OVR+2) = 0 and the pad byte OVR+3 = 0. Returns 0.
 * build.py checks that OVR is 4-byte aligned and SEQ == OVR+2.
 */
        .include "profile.inc"

        .text
        .global boot_lock
boot_lock:
        mov     LOCKED_MODE,d1
        mov     d1,(OVR)
        clr     d0
        retf    [],0
