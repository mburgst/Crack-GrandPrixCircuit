.encoding "petscii_upper"
// Race trainer for Grand Prix Circuit (PAL and NTSC, one build each).
// Loaded as a raw file to $9dc0 right after the race program GP, and only when
// the trainer menu's master switch is on. $9dba-$9f87 still holds the power-up pattern
// in every capture, so neither the CPU nor the VIC uses it. ($9a00-$9bff looks idle to
// the CPU but holds sprites.)
// All game addresses come from trainer-symbols.inc; tools/build_trainer.py finds
// them by code signature in the regional GP files.
//
// Opts is one resident byte, so key presses in a race also hold for later races.
#import "trainer-symbols.asm"

.const OPT_DAMAGE = $01 // F1 (bit 0: tested with LSR)
.const OPT_ENGINE = $02 // F3
.const OPT_SPIN = $04   // F5
.const OPT_GEARS = $08  // F7
.const OPT_TURBO = $10  // SPACE
.const OPT_PILOT = $20  // RETURN
.label PTR = $e4        // inside the loader zero page the adapter saves
.const FLASH_ON = 5
.const FLASH_OFF = 2
.const FLASH_TIME = 12

* = $9dc0
// Called by the resident loader hook with the loader zero page still saved.
// Its first two bytes are reused as GameRow0 scratch once the hooks are set.
.label SaveX = Install
.label Row0 = Install+1
Install:
    ldx #0
!entry:
    lda Hooks,x
    sta PTR
    lda Hooks+1,x
    sta PTR+1
    ldy #0
!byte:
    lda Hooks+2,x
    sta (PTR),y
    inx
    iny
    cpy #4
    bne !byte-
    inx
    inx
    cpx #HooksEnd-Hooks
    bne !entry-
    lda #0
    sta CtrlHeld            // holds a leftover of the menus until the race clears zp $72-$e8
    rts

// address, four new bytes (the last one repeats the original byte or is a NOP)
Hooks:
    .word MainLoop
    .byte $20, <Frame, >Frame, MainLoop3
    .word KeyScan
    .byte $20, <Keys, >Keys, $ea
    .word DamageAdd
    .byte $4c, <Damage, >Damage, DamageAdd3
    .word CrashCall
    .byte $20, <CrashDamage, >CrashDamage, CrashCall3
    .word WallCrash
    .byte $20, <Wall, >Wall, $ea
    .word HeatStore
    .byte $20, <Heat, >Heat, $ea
    .word SpinStart
    .byte $20, <Spin, >Spin, $ea
    .word FKeysRead
    .byte $20, <GameRow0, >GameRow0, FKeysRead3
    .word PauseRead
    .byte $20, <GameRow0, >GameRow0, $29
    .word SpaceRead
    .byte $a9, $ff, $ea, $25         // SPACE no longer doubles as fire
HooksEnd:

// ------------------------------------------------ once per race loop pass
Frame:
    lda DemoMode
    ora Stop
    bne !run+
    ldx #1
    lda Opts
    and #OPT_PILOT
    beq !pilotOff+
    txa                     // on: 1, written every pass
    bne !pilotSet+
!pilotOff:
    cmp PilotOn             // off: 0, written once
    beq !gears+
!pilotSet:
    sta PilotOn
    sta AutoPilot
    sta AutoSteer
    sta AutoSpeed
!gears:
    lda Opts
    and #OPT_GEARS|OPT_TURBO|OPT_PILOT
    beq !gearsOff+
    stx GearsOn
    stx AutoGears
    bne !turbo+
!gearsOff:
    cmp GearsOn
    beq !turbo+
    sta GearsOn
    lda LevelGears
    ora AutoPilot           // the original developer key may still drive
    sta AutoGears
!turbo:
    lda Opts
    and #OPT_TURBO
    bne !turboOn+
    cmp TurboOn
    beq !run+
    sta TurboOn
    sta Turbo
    bcc !run+               // always: CMP of 0 with TurboOn 1 cleared carry (STA keeps flags)
!turboOn:
    stx TurboOn
    lda Turbo
    bne !run+
    stx Turbo
    lda #220
    jsr SetSpeed
!run:
    jmp RaceStep

// ------------------------------------------------ trainer keys, every frame IRQ
// F1 no damage, F3 engine, F5 no spin, F7 automatic gears, SPACE turbo,
// RETURN autopilot. With the trainer loaded the game's own F3 (music) and
// F7 (pause) move to T and P (GameRow0 below), and SPACE no longer acts as
// the fire button for gear changes. To change the keys, edit KeyRow/KeyCol:
// entries 0-5 are the trainers (bits in KeyBit), 6 and 7 stand in for F7/F3.
Keys:
    lda Flash
    beq !scan+
    dec Flash
    bne !scan+
    lda #0
    sta $d020
!scan:
    ldx #5
!next:
    jsr Down
    bcc !hit+
    dex
    bpl !next-
    inx                     // X = 0: no key, release the latch
    stx Latch
    beq !done+
!hit:
    lda Latch
    bne !done+
    inc Latch
    ldy #FLASH_ON
    lda Opts
    eor KeyBit,x
    ora #$40                // bit 6: a trainer key was used, no lap records
    sta Opts
    and KeyBit,x
    bne !color+
    ldy #FLASH_OFF
!color:
    sty $d020
    lda #FLASH_TIME
    sta Flash
!done:
    // replaced: lda #0, sta CtrlHeld. CtrlHeld is 1 when the previous scan saw CTRL
    // and C= held, the original developer keys: then no lap records either.
    lsr CtrlHeld            // clears it (only 0 or 1)
    bcc !rts+
    lda #$40
    ora Opts
    sta Opts
!rts:
    rts

// Key X down? Carry clear = down. A joystick in port 2 pulls rows low, one in
// port 1 pulls columns low: a column that is low without any selected row only
// counts if the stick pulls the key's own row.
Down:
    lda #$ff
    sta $dc00
    lda KeyCol,x
    and $dc01
    bne !row+
    lda KeyRow,x
    eor #$ff
    and $dc00
    bne !out+
!row:
    lda KeyRow,x
    sta $dc00
    lda KeyCol,x
    and $dc01
!out:
    cmp #1
    rts

//              F1    F3    F5    F7    SPACE RETURN P     T
KeyRow:   .byte $fe,  $fe,  $fe,  $fe,  $7f,  $fe,   $df,  $fb
KeyCol:   .byte $10,  $20,  $40,  $08,  $10,  $02,   $02,  $40
KeyBit:   .byte OPT_DAMAGE, OPT_ENGINE, OPT_SPIN, OPT_GEARS, OPT_TURBO, OPT_PILOT
GameBit:  .byte $f7, $df    // P clears F7 (bit 3), T clears F3 (bit 5)

// ------------------------------------------------ the game's own F3/F7 reads
// Replaces LDA $DC01 (row 0 selected) in the race key scan and in the pause
// loop: F3 and F7 read as released, P stands in for F7, T for F3.
GameRow0:
    php                     // the pause loop runs with the IRQ on
    sei
    stx SaveX
    lda $dc01
    ora #$28
    sta Row0
    ldx #7
!next:
    jsr Down
    bcs !miss+
    lda Row0
    and GameBit-6,x
    sta Row0
!miss:
    dex
    cpx #6
    bcs !next-
    lda #$fe
    sta $dc00
    ldx SaveX
    plp
    lda Row0                // the caller tests it with AND
    rts

// ------------------------------------------------ effects
Damage:                     // replaces ldx LevelDamage; beq rts
    ldx LevelDamage
    beq !rts+
CrashDamage:
    lda Opts
    lsr                     // OPT_DAMAGE is bit 0
    bcs !rts+
    inc DamageCount
    jmp DamageDraw
!rts:
    rts

Wall:                       // replaces lda #$3c, sta DamageCount
    lda Opts
    lsr
    bcs !rts-
    lda #$3c
    sta DamageCount
    rts

Heat:                       // replaces sta EngineHeat, cmp #$78 (carry set = blown)
    sta EngineHeat
    cmp #$78
    bcc !rts-
    lda Opts
    and #OPT_ENGINE
    beq !blown+
    lda #$77
    sta EngineHeat
    clc
    rts
!blown:
    sec
    rts

Spin:                       // replaces lda #8, sta Stop
    lda Opts
    and #OPT_SPIN
    bne !rts-
    lda #8
    sta Stop
    rts

PilotOn: .byte 0
GearsOn: .byte 0
TurboOn: .byte 0
Flash: .byte 0
Latch: .byte 0
TrainerEnd:
.errorif TrainerEnd > $9f88, "race trainer exceeds $9dc0-$9f87"
