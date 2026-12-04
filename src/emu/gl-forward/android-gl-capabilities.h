static __thread u32 android_gl_error;
static void android_gl_set_error(u32 error){if(!android_gl_error)android_gl_error=error;}
static int android_gl_extension_supported(const char *name,size_t length){
 static const char *const supported[]={"GL_EXT_blend_minmax","GL_EXT_color_buffer_float","GL_EXT_color_buffer_half_float","GL_EXT_frag_depth","GL_EXT_shader_texture_lod","GL_EXT_sRGB","GL_EXT_sRGB_write_control","GL_EXT_texture_filter_anisotropic","GL_EXT_texture_format_BGRA8888","GL_EXT_texture_norm16","GL_EXT_texture_sRGB_decode","GL_EXT_texture_compression_s3tc","GL_EXT_texture_compression_dxt1","GL_EXT_texture_compression_s3tc_srgb","GL_EXT_texture_compression_bptc","GL_EXT_texture_compression_rgtc","GL_ANGLE_texture_compression_dxt3","GL_ANGLE_texture_compression_dxt5","GL_KHR_texture_compression_astc_ldr","GL_OES_compressed_ETC1_RGB8_texture","GL_EXT_compressed_ETC1_RGB8_sub_texture","GL_OES_depth24","GL_OES_depth32","GL_OES_depth_texture","GL_OES_element_index_uint","GL_OES_packed_depth_stencil","GL_OES_standard_derivatives","GL_OES_texture_float","GL_OES_texture_float_linear","GL_OES_texture_half_float","GL_OES_texture_half_float_linear","GL_OES_texture_npot"};
 for(unsigned i=0;i<sizeof(supported)/sizeof(*supported);i++)if(strlen(supported[i])==length&&!memcmp(supported[i],name,length))return 1;
 return 0;
}
static void android_gl_filter_extensions(char *text){
 char *out=text,*p=text;
 while(*p){while(*p==' ')p++;if(!*p)break;char *end=strchr(p,' ');size_t n=end?(size_t)(end-p):strlen(p);
  if(android_gl_extension_supported(p,n)){if(out!=text)*out++=' ';memmove(out,p,n);out+=n;}
  p+=n;if(*p)p++;
 }
 *out=0;
}
const char *glGetString(u32 name);
static u32 android_gl_extension_count(void){const char *p=glGetString(0x1f03);u32 count=0;while(p&&*p){while(*p==' ')p++;if(!*p)break;count++;p=strchr(p,' ');}return count;}
