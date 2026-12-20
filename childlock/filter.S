/* Child lock: replacement for the firmware's input filter function (MN10300 / AM33).
 *
 * The camera's application main loop asks a small function "is this input enabled?" before it handles a
 * key event, and drops the event when the answer is 0. This file is the replacement for that function.
 * All firmware-specific numbers (addresses, key and event codes) come from profile.inc, which build.py
 * generates from your private profile.json; none are in this repository.
 *
 * Entry: d0 = input event, 0xCCCCkkkk with CCCC = class (push / release / jog...) and kkkk = key code;
 *        or a bare 16-bit key code when the firmware only queries a key's state (class 0).
 * Exit:  d0 = 1 deliver, 0 drop.
 *
 * State: OVR (u16) = the firmware's mode-dial override: 0 = follow the real dial (unlocked),
 *                    LOCKED_MODE (iAUTO) = locked. boot.S sets it at power-on.
 *        SEQ (u8)  = progress through the secret sequence.
 *
 * Secret sequence (push events only): MENU, MENU, OK, OK, MENU toggles the lock; the final MENU is swallowed.
 * While locked, only key events are filtered (push, release, jog dial / control ring). Allowed keys:
 * zoom in/out, power, shutter half/full, movie, flash pop-up switch. Never filtered: state queries, state
 * events (mode dial, card cover, HDMI, ...) and every other event class (e.g. power-down/sleep requests).
 *
 * build.py checks the code-layout assumptions used by the range checks below:
 *   ZOOM_UP, ZOOM_UP+1 (zoom down), ZOOM_UP+2 (power); SHUTTER_HALF, SHUTTER_HALF+1 (full);
 *   CLASS_RELEASE == CLASS_PUSH+1; CLASS_JOG == CLASS_PUSH+3.
 */
        .include "profile.inc"

        .text
        .global input_enabled
input_enabled:
        mov     d0,d3
        exthu   d3                      /* d3 = 16-bit key code */
        mov     d0,d2
        lsr     16,d2                   /* d2 = event class (0 = state query) */

        /* ---- secret-sequence detector: key push events only ---- */
        cmp     CLASS_PUSH,d2
        bne     check
        movbu   (SEQ),d1                /* d1 = progress 0..4 */
        mov     d1,d0                   /* steps 2,3 expect OK; steps 0,1,4 expect MENU */
        add     -2,d0
        cmp     2,d0
        bcs     exp_ok
        mov     K_MENU,d0
        bra     compare
exp_ok:
        mov     K_OK,d0
compare:
        cmp     d0,d3
        bne     mismatch
        inc     d1                      /* right key: next step */
        cmp     5,d1
        bne     store
        /* sequence complete: toggle the lock */
        clr     d1
        movbu   d1,(SEQ)
        movhu   (OVR),d0
        xor     LOCKED_MODE,d0          /* LOCKED_MODE <-> 0 */
        movhu   d0,(OVR)
        mov     EV_DIAL,d0              /* post a "mode dial changed" event so the app re-reads the dial */
        clr     d1
        call    notify,[d2],8
        clr     d0                      /* swallow the final MENU */
        bra     done
mismatch:                               /* fallback (KMP) for MENU MENU OK OK MENU: */
        cmp     K_MENU,d3               /*   a wrong MENU after "MENU MENU" keeps 2, any other wrong MENU -> 1, */
        beq     mis_menu                /*   any other wrong key -> 0                                         */
        clr     d1
        bra     store
mis_menu:
        cmp     2,d1
        beq     store
        mov     1,d1
store:
        movbu   d1,(SEQ)

        /* ---- filter ---- */
check:
        movhu   (OVR),d0
        cmp     0,d0
        beq     allow                   /* unlocked: deliver everything (stock behaviour) */
        mov     d2,d0                   /* filter only push, release and jog/ring classes */
        add     -CLASS_PUSH,d0
        cmp     2,d0
        bcs     key
        cmp     3,d0
        bne     allow
key:
        mov     d3,d0                   /* zoom up, zoom down, power */
        add     -ZOOM_UP,d0
        cmp     3,d0
        bcs     allow
        mov     d3,d0                   /* shutter half, full */
        add     -SHUTTER_HALF,d0
        cmp     2,d0
        bcs     allow
        cmp     K_MOVIE,d3
        beq     allow
        cmp     K_FLASH,d3              /* flash pop-up switch: a physical state, not a button */
        beq     allow
        clr     d0
        bra     done
allow:
        mov     1,d0
done:
        ret     [d2,d3,a2],16
