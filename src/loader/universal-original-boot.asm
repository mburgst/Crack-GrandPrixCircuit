; Original-audio-only universal bootstrap. No music/replay selection or patch.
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
    beq SelectRegion
    cmp #$85
    bne MenuWait
SelectRegion:
    lda $02a6
    beq NtscRegion
    lda #$50
    bne NameReady
NtscRegion:
    lda #$4e
NameReady:
    sta BootstrapName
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
    lda #$0d
    jsr $ffd2
    lda #$3f
    jsr $ffd2
    jmp MenuWait
ActiveDevice: !byte 8
BootstrapName: !text "PB"
MenuText:
!text "GRAND PRIX CIRCUIT",13,13
!text "ORIGINAL MUSIC AND REPLAY",13
!text "ALL THREE SID VOICES + DIGIS",13,13
!text "RETURN/F1: START",13,13
!text "PAL/NTSC SELECTED AUTOMATICALLY",13,0
MenuEnd:
!if MenuEnd > $c200 { !error "Universal menu exceeds copied 512 bytes" }
}
!fill $0c00-*,0
