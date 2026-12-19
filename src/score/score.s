; Original sector ABI mapped to separate preallocated native Krill files.
; A=0 read / 1 write, X=sector 0..20, Y=track (must be 1), $04/$05=buffer.
; Transient workspace selected at link time and qualified per sector-call scene.
; Native loader and player ZP are preserved; overlapping PA is invalidated.
; Writes restore pending bytes even when readback or device errors occur.
        .setcpu "6502"
        .ifndef SCOREINVALIDATEPA
SCOREINVALIDATEPA = 0
        .endif
        .segment "DISKIO_PLUGIN"
        .org SCOREBASE-2
        .word *+2
        .import save,loadraw
        .importzp loadaddrlo,loadaddrhi
        .export ScoreSector,ScoreParams,ScoreName,ScoreEnd
        .export ScoreOperation,ScoreStatus,ScoreWanted,ScoreZp

ScoreSector:
        sta ScoreOperation
        stx ScoreSectorNumber
        sty ScoreTrack
        php
        sei
        lda $01
        sta SavedPort
        lda #$35
        sta $01
        ; SEI does not mask the digi NMI. Stop its timers before taking a
        ; coherent snapshot of any game zero-page state.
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
        lda $dd00
        sta SavedBank
        and #3
        sta $dd00
        ldx #2
SaveZp:
        lda $00,x
        sta ScoreZp,x
        inx
        bne SaveZp
        lda $04
        sta ScoreParams+2
        sta ScoreParams+6
        lda $05
        sta ScoreParams+3
        sta ScoreParams+7
        lda #$ff
        sta ScoreStatus
        lda ScoreTrack
        cmp #1
        beq TrackAccepted
        jmp RestoreHardware
TrackAccepted:
        ldx ScoreSectorNumber
        cpx #21
        bcc SectorAccepted
        jmp RestoreHardware
SectorAccepted:
        lda SectorNames,x
        sta ScoreName+1
        lda ScoreOperation
        beq ReadSector
        cmp #1
        bne RestoreHardware
        ldy #0
SaveWanted:
        lda ($04),y
        sta ScoreWanted,y
        iny
        bne SaveWanted
        ldx #<ScoreParams
        ldy #>ScoreParams
        jsr save
        sta ScoreStatus
        bcs RestoreWanted
        ; Force a fresh device read; a stale RAM match cannot pass.
        lda ScoreParams+2
        sta $04
        lda ScoreParams+3
        sta $05
        ldy #0
PoisonReadback:
        lda ScoreWanted,y
        eor #$ff
        sta ($04),y
        iny
        bne PoisonReadback
        jsr LoadSector
        sta ScoreStatus
        bcs RestoreWanted
        lda ScoreParams+2
        sta $04
        lda ScoreParams+3
        sta $05
        ldy #0
CompareReadback:
        lda ($04),y
        cmp ScoreWanted,y
        bne ReadbackMismatch
        iny
        bne CompareReadback
        beq RestoreWanted
ReadbackMismatch:
        lda #$fd
        sta ScoreStatus
RestoreWanted:
        lda ScoreParams+2
        sta $04
        lda ScoreParams+3
        sta $05
        ldy #0
RestoreWantedLoop:
        lda ScoreWanted,y
        sta ($04),y
        iny
        bne RestoreWantedLoop
        beq RestoreHardware
ReadSector:
        jsr LoadSector
        sta ScoreStatus
RestoreHardware:
        ; Restore the entire player state before exposing it to any new NMI.
        ldx #2
RestoreZpLoop:
        lda ScoreZp,x
        sta $00,x
        inx
        bne RestoreZpLoop
        .if SCOREINVALIDATEPA
        ; This workspace overwrote PA. Match original P0's cache protocol so
        ; the next menu needing PA reloads the original resource. Do this
        ; after restoring ZP and before exposing state to IRQ/NMI again.
        lda $9d
        and #$f7
        sta $9d
        .endif
        lda SavedBank
        sta $dd00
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
        lda SavedPort
        sta $01
        plp
        lda ScoreStatus
        beq Success
        sec
        rts
Success:
        clc
        rts
LoadSector:
        lda ScoreParams+2
        sta loadaddrlo
        lda ScoreParams+3
        sta loadaddrhi
        ldx #<ScoreName
        ldy #>ScoreName
        sec
        jmp loadraw

ScoreName: .byte $48,$30,0
SectorNames: .byte $30,$31,$32,$33,$34,$35,$36,$37,$38,$39,$41,$42,$43,$44,$45,$46,$47,$48,$49,$4a,$4b
ScoreParams: .word ScoreName,$0200,$0100,$0200,SCOREBACKUP
ScoreOperation: .byte 0
ScoreSectorNumber: .byte 0
ScoreTrack: .byte 0
ScoreStatus: .byte 0
SavedPort: .byte 0
SavedBank: .byte 0
NmiMask: .byte 0
SavedTimers: .res 4,0
TimerLow: .byte $0e,$0f,$0e,$0f
TimerHigh: .byte $dc,$dc,$dd,$dd
ScoreZp: .res 256,0
ScoreWanted: .res 256,0
ScoreEnd:
