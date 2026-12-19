; Universal 1581 bootstrap: visible choice, hardware-region detection, then
; ordinary KERNAL LOAD of a separately derived regional Krill bootstrap.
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
    beq OriginalMode
    cmp #$31
    beq OriginalMode
    cmp #$85
    beq OriginalMode
    cmp #$32
    beq BoostMode
    cmp #$86
    bne MenuWait
BoostMode:
    lda #$58
    bne SelectRegion
OriginalMode:
    lda #$42
SelectRegion:
    sta BootstrapName+1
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
!text "1  ORIGINAL: 3 SID VOICES + DIGI",13
!text "2  8580 BOOST: 2 VOICES + DIGI",13,13
!text "BOOST REPLACES SID VOICE 3.",13
!text "RETURN/F1: ORIGINAL    F3: BOOST",13,13
!text "PAL/NTSC SELECTED AUTOMATICALLY",13,0
MenuEnd:
!if MenuEnd > $c200 { !error "Universal menu exceeds copied 512 bytes" }
}
!fill $0c00-*,0
