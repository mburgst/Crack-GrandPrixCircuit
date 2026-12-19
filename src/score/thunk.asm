; Append inside the resident game adapter, after its existing data.
; The game metadata table supplies SP's load/end from the score manifest.
; SP contains Dali-compressed score.prg. ScoreEntry is the generated, qualified
; workspace; it must stay above the live P4/P8 score-screen overlays.
ScoreRead:
    lda #0
    beq ScoreLoadTransient
ScoreWrite:
    lda #1
ScoreLoadTransient:
    pha
    txa
    pha
    tya
    pha
    lda $04
    pha
    lda $05
    pha
    ldx #$53
    ldy #$50
    jsr GameLoad
    bcs ScoreThunkFailed
    pla
    sta $05
    pla
    sta $04
    pla
    tay
    pla
    tax
    pla
    jmp ScoreEntry
ScoreThunkFailed:
    pla
    sta $05
    pla
    sta $04
    pla
    pla
    pla
    lda #$ff
    sec
    rts
