#include <dlfcn.h>
#include <stdio.h>
extern char **environ;
int main(int argc,char**argv){void*h=dlopen("/Applications/UTM.app/Contents/Frameworks/qemu-aarch64-softmmu.framework/Versions/A/qemu-aarch64-softmmu",RTLD_NOW|RTLD_LOCAL);if(!h){fprintf(stderr,"%s\n",dlerror());return 1;}void(*init)(int,char**,char**)=dlsym(h,"qemu_init");void(*loop)(void)=dlsym(h,"qemu_main_loop");void(*cleanup)(void)=dlsym(h,"qemu_cleanup");if(!init||!loop||!cleanup)return 2;init(argc,argv,environ);loop();cleanup();return 0;}
