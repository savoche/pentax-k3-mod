ENTRY(am_entry)
fw_cam        = 0x026DFB6C;
fw_set_cur    = 0x026DFEB4;
fw_set_put    = 0x026EF25C;
fw_lens_type  = 0x026E340C;
fw_mode       = 0x026E0960;
fw_step2      = 0x025299BC;
fw_step3      = 0x025298D8;
fw_sw         = 0x026DA3E0;
fw_ftab       = 0x02A35F88;
fw_focal_mm   = 0x02A37366;
fw_foc_set    = 0x026EF2E0;
fw_exif_cont  = 0x0281A540;
fw_mn_fnum    = 0x025BE410;
fw_mn_focal   = 0x025BDA00;
fw_exif_mode  = 0x028198D4;
fw_tag_word   = 0x026AD868;
fw_tag_half   = 0x026AD850;
fw_tag_copy   = 0x026AD87C;
fw_push_back  = 0x02698C80;
fw_tag_alloc  = 0x026ADCB8;
fw_tag_ascii  = 0x02778AF0;
fw_tag_delete = 0x02778B10;
fw_snap_get   = 0x026ECB0C;
fw_get_otm    = 0x024C406C;
fw_item       = 0x026DA9B4;
fw_cfgobj     = 0x026F2788;
fw_capab      = 0x026F4E08;
fw_lvfree     = 0x024E5B74;
fw_ld_ctor    = 0x026D9E98;
fw_ld_fill    = 0x026E3404;
fw_ld_item    = 0x026DA13C;
fw_ld_dtor    = 0x026DA128;
fw_avl_free   = 0x024E5C5C;
fw_avl_zero   = 0x024E5C68;
fw_lever_get  = 0x024E828C;
fw_shot_kmd   = 0x025837E8;
fw_dial_done  = 0x0252B930;
fw_dial_tv    = 0x0252B990;
fw_front_done = 0x0252C15C;
fw_front_cont = 0x0252BCB8;
fw_val_cont   = 0x026E7B10;
fw_st_cont    = 0x0236B358;
fw_mlr_cont   = 0x0250D3DC;
fw_mlg1_cont  = 0x026E6D14;
fw_mlg2_cont  = 0x026E6BC8;
fw_mlg3_free  = 0x026E6E2C;
fw_mlg3_cont  = 0x026E6E20;
MEMORY { CODE (rx) : ORIGIN = 0x02B18000, LENGTH = 0x2000 }
am_nprof = 0x02B1A000;
am_prof  = 0x02B1A004;
am_3rd   = 0x02B1B000;
SECTIONS {
  .text : { KEEP(*(.text.entry)) *(.text*) *(.rodata*) } > CODE
  .data : { *(.data*) } > CODE
  .bss  : { *(.bss*) *(COMMON) } > CODE
  /DISCARD/ : { *(.ARM.exidx*) *(.ARM.extab*) *(.ARM.attributes) *(.comment) }
}
ASSERT(SIZEOF(.data) == 0, "data not empty")
ASSERT(SIZEOF(.bss) == 0, "bss not empty")
ASSERT(am_entry == 0x02B18000, "entry")
