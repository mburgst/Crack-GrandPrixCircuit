; Original-derived two-character load ABI -> our generic Krill/Dali dependency.
; No external crack code. Addresses are generated from the pinned loader build.
!source "game-symbols.inc"
* = $0356

GameLoad:
    lda #0
    beq EnterLoad
GameLoadTo:
    lda #1
EnterLoad:
    stx FileName
    sty FileName+1
    sta UseDestination
    php
    sei
    lda $01
    pha
    lda #$35
    sta $01
    lda $04
    sta Requested
    lda $05
    sta Requested+1
    ; Pause the original timer threads without changing their write-only
    ; latches. This profile uses native Krill and has no KERNAL fallback.
    ldx #3
PauseTimers:
    lda TimerLow,x
    sta TimerRead+1
    sta TimerWrite+1
    lda TimerHigh,x
    sta TimerRead+2
    sta TimerWrite+2
TimerRead:
    lda $ffff
    sta SavedTimers,x
    and #$fe
TimerWrite:
    sta $ffff
    dex
    bpl PauseTimers
    lda #$7f
    sta $dd0d
    lda $dd0d
    ldx #0
SaveZp:
    lda LoaderZp,x
    pha
    inx
    cpx #LoaderZpBytes
    bne SaveZp
    lda $dd00
    sta SavedBank
    and #3
    sta $dd00
    ldx #0
FindFile:
    lda Metadata,x
    cmp FileName
    bne NextFile
    lda Metadata+1,x
    cmp FileName+1
    beq FoundFile
NextFile:
    txa
    clc
    adc #6
    tax
    cpx #MetadataBytes
    bne FindFile
    lda #$ff
    bne FailedLoad
FoundFile:
    lda Metadata+2,x
    sta $0109
    lda Metadata+3,x
    sta $010a
    lda #0
    sta LoaderOffset
    sta LoaderOffset+1
    lda UseDestination
    beq RegularDestination
    sec
    lda Requested
    sbc $0109
    sta LoaderOffset
    lda Requested+1
    sbc $010a
    sta LoaderOffset+1
RegularDestination:
    clc
    lda Metadata+4,x
    adc LoaderOffset
    sta $04
    lda Metadata+5,x
    adc LoaderOffset+1
    sta $05
    clc
    lda $0109
    adc LoaderOffset
    sta $0109
    lda $010a
    adc LoaderOffset+1
    sta $010a
    ldx #<FileName
    ldy #>FileName
    lda UseDestination
    cmp #1
    jsr KrillLoadCompd
FailedLoad:
    sta LastLoadStatus
    ldx #LoaderZpBytes-1
RestoreZp:
    pla
    sta LoaderZp,x
    dex
    bpl RestoreZp
    lda SavedBank
    sta $dd00
    ; Restore only the timer sources that were running. The game uses CIA2
    ; timers for its NMI stream; RESTORE-key remains disabled during I/O.
    lda SavedTimers+2
    and #1
    sta NmiMask
    lda SavedTimers+3
    and #1
    asl
    ora NmiMask
    beq NoTimerNmi
    ora #$80
    sta $dd0d
NoTimerNmi:
    ldx #3
RestoreTimers:
    lda TimerLow,x
    sta TimerRestore+1
    lda TimerHigh,x
    sta TimerRestore+2
    lda SavedTimers,x
TimerRestore:
    sta $ffff
    dex
    bpl RestoreTimers
    pla
    sta $01
    plp
    lda LastLoadStatus
    beq LoadSucceeded
    sec
    rts
LoadSucceeded:
    clc
    rts

SectorUnqualified:
    inc SectorCalls
    lda #$ff
    sec
    rts
FatalBrk:
    sei
    lda #$35
    sta $01
    lda #2
    sta $d020
FatalLoop:
    jmp FatalLoop

FileName: !byte 0,0,0
UseDestination: !byte 0
Requested: !word 0
LastLoadStatus: !byte 0
SectorCalls: !byte 0
SavedBank: !byte 0
NmiMask: !byte 0
SavedTimers: !fill 4,0
TimerLow: !byte $0e,$0f,$0e,$0f
TimerHigh: !byte $dc,$dc,$dd,$dd
AdapterEnd:
!if AdapterEnd > $0500 { !error "Adapter overlaps native Krill" }
