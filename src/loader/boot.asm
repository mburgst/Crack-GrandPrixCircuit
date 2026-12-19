; BASIC bootstrap, generic loader installer and original-derived GO handoff.
!source "game-symbols.inc"
* = $0801
!byte $0b,$08,$0a,$00,$9e
!text "2304"
!byte 0,0,0
* = $0900
Boot:
    sei
    lda $02a6
    eor #1
    and #1
    beq PalClock
    lda #$80
PalClock:
    sta ClockFlag
    lda $ba
    sta BootDevice
    lda #$0b
    sta $d011
    ; The KERNAL IRQ vector remains intact during installation.
    ldx #0
CopyResident:
    lda RuntimeSource+$200,x
    sta $0500,x
    lda RuntimeSource+$300,x
    sta $0600,x
    lda RuntimeSource+$400,x
    sta $0700,x
    inx
    bne CopyResident
    jsr KrillInstall
    bcs InstallFailure
    sei
    lda #$7f
    sta $dc0d
    sta $dd0d
    lda $dc0d
    lda $dd0d
    lda #0
    sta $d01a
    sta $d015
    ldx #0
CopyRuntime:
    lda RuntimeSource+$000,x
    sta $0300,x
    lda RuntimeSource+$100,x
    sta $0400,x
    inx
    bne CopyRuntime
    ; Preserve installer patches in the resident (CMD drive support).
    ldx #0
CopyMetadata:
    lda RuntimeSource+$480,x
    sta Metadata,x
    inx
    cpx #MetadataBytes
    bne CopyMetadata
    ; Initialize the original IRQ/NMI dispatch chain.
    lda #$3b
    sta $0100
    sta $0104
    lda #$50
    sta $0102
    lda #$03
    sta $0101
    sta $0103
    sta $0105
    lda #$0d
    sta $fffe
    lda #$44
    sta $fffa
    lda #3
    sta $ffff
    sta $fffb
    lda ClockFlag
    sta $dc0e
    lda #$35
    sta $01
    cli
    lda ClockFlag
    jmp StartupTail
InstallFailure:
    sei
    lda #2
    sta $d020
    jmp InstallFailure
ClockFlag: !byte 0
BootDevice: !byte 8
!if * > $1000 { !error "Boot overlaps installer" }
* = $1000
!binary "install.prg",,2
!if * > $2b80 { !error "Installer overlaps high startup tail" }
* = $2b80
StartupTail:
    bpl LoadGo
    ; The original NTSC GO lacks PAL GO's first LOAD CM instruction.
    ldx #$43
    ldy #$4d
    jsr $0300
    bcs HighFailure
LoadGo:
    ldx #$47
    ldy #$4f
    jsr $0300
    bcs HighFailure
    jmp $6000
HighFailure:
    jmp FatalBrk
!if * > $2c00 { !error "Installer overlaps runtime template" }
* = $2c00
RuntimeSource:
!binary "runtime.bin"
