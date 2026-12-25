.encoding "petscii_upper"
// Lap record lock for games with the trainers off (file "WD", one for PAL and NTSC).
// With the master switch off the loader hook loads this instead of the race trainer,
// right after GP. It only replaces the race key scan's "lda #0, sta CtrlHeld" with a
// call that sets bit 6 of Opts ($077a, "a trainer key was used") when the previous
// scan saw CTRL and C= held, the original developer keys. The score thunk then reads
// the disk table back instead of writing it. Everything else stays the original game.
// Input symbols (both regions): KeyScanPal KeyScanNtsc CtrlHeld Opts
#import "watch-symbols.asm"
.label PTR = $e4            // inside the loader zero page the adapter saves

* = $9dc0                   // the race trainer's place, unused while it is not loaded
Install:                    // called by the resident loader hook; A = 0 returns success
    ldx #5
!:  lda KeyScanPal,x        // which GP is in memory: its key scan starts with Sig
    cmp Sig,x
    bne !ntsc+
    dex
    bpl !-
    lda #<KeyScanPal
    ldy #>KeyScanPal
    bne !patch+
!ntsc:
    ldx #5
!:  lda KeyScanNtsc,x
    cmp Sig,x
    bne !done+              // neither: leave the game alone
    dex
    bpl !-
    lda #<KeyScanNtsc
    ldy #>KeyScanNtsc
!patch:
    sta PTR
    sty PTR+1
    ldy #3
!:  lda Patch,y
    sta (PTR),y
    dey
    bpl !-
!done:
    lda #0
    sta CtrlHeld            // holds a leftover of the menus until the race clears zp $72-$e8
    rts
Sig:   .byte $a9, $00, $85, CtrlHeld, $a9, $fd
Patch: .byte $20, <Watch, >Watch, $ea

Watch:
    lsr CtrlHeld            // clears it (only 0 or 1), carry = developer keys held
    bcc !+
    lda #$40
    ora Opts
    sta Opts
!:  rts
WatchEnd:
.errorif WatchEnd > $9f88, "watch exceeds $9dc0-$9f87"
