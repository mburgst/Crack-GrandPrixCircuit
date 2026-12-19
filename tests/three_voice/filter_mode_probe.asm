; Synthetic three-voice + volume-DAC stimulus. No Grand Prix Circuit data.
; Mode affects only D418 high bits. Tonal registers are identical per setting.
* = $1000
Setup:
    sei
    lda #$35
    sta $01
    lda #$7f
    sta $dc0d
    sta $dd0d
    lda #0
    sta $d01a
    sta $d011
    sta $d015
    sta $dc0e
    sta $dd0e
    ldx #$18
Clear:
    sta $d400,x
    dex
    bpl Clear
    ldx #$14
Registers:
    lda VoiceRegisters,x
    sta $d400,x
    dex
    bpl Registers
    lda #7
    sta $d415
    lda #$ff
    sta $d416
    lda #0
    sta $d417
    rts

Capture:
    lda GroupLow
    sta $02f0
    lda GroupHigh
    sta $02f1
    ldx #0
Sample:
    lda Sine,x
    ora Mode
    sta $d418
DelayCount = *+1
    ldy #16
Delay:
    dey
    bne Delay
    nop
    inx
    cpx #64
    bne Sample
    ldx #0
    dec $02f0
    bne Sample
    dec $02f1
    bne Sample
    rts

Mode: !byte 0
GroupLow: !byte 128
GroupHigh: !byte 1
VoiceRegisters:
    ; C4/E4/G4, all saws, sustain F, no sync/ring/TEST.
    ; Frequencies below are replaced by the Python runner for the region.
    !byte 0,0,0,$08,$21,0,$f0
    !byte 0,0,0,$08,$21,0,$f0
    !byte 0,0,0,$08,$21,0,$f0
Sine:
    !fill 64,0
