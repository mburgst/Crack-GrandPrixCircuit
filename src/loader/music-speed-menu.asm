; PAL-only intro-music speed choice. NTSC hardware uses the original NTSC game.
; The choice selects a regional bootstrap; its filename adapter retains that
; choice across every later TI reload. No SID voice or waveform is replaced.
!ifndef PAL_DISK { PAL_DISK = 0 }
!ifndef MATCH_NTSC_PITCH { MATCH_NTSC_PITCH = 1 }
* = $0801
!byte $0b,$08,$0a,$00,$9e
!text "2304"
!byte 0,0,0
* = $0900
    sei
    ldx #0
CopyMenu:
    lda MenuSource,x
    sta $c000,x
    lda MenuSource+$100,x
    sta $c100,x
    inx
    bne CopyMenu
    cli
    jmp $c000
* = $0a00
MenuSource:
!pseudopc $c000 {
UniversalMenu:
    lda $ba
    cmp #8
    bcs HaveDevice
    lda #8
HaveDevice:
    sta ActiveDevice
    lda $02a6
    bne PalMachine
SelectNtscMachine:
!if PAL_DISK {
    lda #$93
    jsr $ffd2
    ldx #0
WrongDiskPrint:
    lda WrongDiskText,x
    beq WrongDisk
    jsr $ffd2
    inx
    bne WrongDiskPrint
WrongDisk:
    jmp WrongDisk
} else {
    lda #$4e
    sta BootstrapName
    lda #$42
    sta BootstrapName+1
    jmp LoadBootstrap
}
PalMachine:
    lda #$93
    jsr $ffd2
    ldx #0
PrintMenu:
    lda MenuText,x
    beq MenuWait
    jsr $ffd2
    inx
    bne PrintMenu
MenuWait:
    jsr $ffe4
    beq MenuWait
    cmp #$0d
    beq PalSpeed
    cmp #$31
    beq PalSpeed
    cmp #$85
    beq PalSpeed
    cmp #$32
    beq NtscSpeed
    cmp #$86
    bne MenuWait
NtscSpeed:
    lda #$58
    bne SelectPalBootstrap
PalSpeed:
    lda #$42
SelectPalBootstrap:
    sta BootstrapName+1
    lda #$50
    sta BootstrapName
LoadBootstrap:
    lda #2
    ldx #<BootstrapName
    ldy #>BootstrapName
    jsr $ffbd
    lda #1
    ldx ActiveDevice
    ldy #1
    jsr $ffba
    lda #0
    jsr $ffd5
    bcs UniversalLoadError
    jmp $0900
UniversalLoadError:
    ldx #0
RetryPrint:
    lda RetryText,x
    beq RetryWait
    jsr $ffd2
    inx
    bne RetryPrint
RetryWait:
    jsr $ffe4
    cmp #$0d
    bne RetryWait
    ; Retain the selected region/speed and device after a failed LOAD.
    ; In particular, NTSC's NB must never enter the PAL-only selector.
    jmp LoadBootstrap
ActiveDevice: !byte 8
BootstrapName: !text "PB"
RetryText:
!byte 13
!text "?LOAD ERROR - RETURN TO RETRY",13,0
MenuText:
!text "GRAND PRIX CIRCUIT",13,13
!text "PAL MACHINE - INTRO MUSIC SPEED?",13,13
!text "1/F1  PAL SPEED (ORIGINAL)",13
!text "2/F3  NTSC SPEED",13,13
!text "RETURN: PAL SPEED",13
!if MATCH_NTSC_PITCH {
!text "NTSC OPTION: TEMPO AND PITCH",13
} else {
!text "NTSC OPTION: TEMPO ONLY",13
}
!text "ALL THREE SID VOICES + DIGIS",13,0
!if PAL_DISK {
WrongDiskText:
!text "USE NTSC OR UNIVERSAL DISK",13,0
}
MenuEnd:
!if MenuEnd > $c200 { !error "Music speed menu exceeds copied 512 bytes" }
}
!fill $0c00-*,0
