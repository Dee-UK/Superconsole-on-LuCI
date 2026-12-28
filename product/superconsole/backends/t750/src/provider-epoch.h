/* No subprocesses: libqlril owns a competing waitpid(-1) reaper thread.
 * Bind one exact provider executable to its PID and Linux start time. */
#include <dirent.h>
#include <limits.h>
static int provider_epoch_at(const char *root,const char *name,const char *exe,char value[96]){
 DIR *dir=opendir(root);if(!dir)return 0;
 struct dirent *entry;unsigned matches=0;char selected[96]={0};
 while((entry=readdir(dir))){
  const char *id=entry->d_name;if(!*id||strspn(id,"0123456789")!=strlen(id))continue;
  errno=0;char *end;long pid=strtol(id,&end,10);if(errno||*end||pid<1||pid>INT_MAX)continue;
  char path[PATH_MAX],target[PATH_MAX],line[2048],again[2048];
  if(snprintf(path,sizeof(path),"%s/%s/stat",root,id)>=(int)sizeof(path))continue;
  FILE *f=fopen(path,"r");if(!f)continue;int ok=fgets(line,sizeof(line),f)!=NULL;fclose(f);if(!ok)continue;
  char *begin=strchr(line,'('),*tail=strrchr(line,')');
  if(!begin||!tail||tail<=begin||(size_t)(tail-begin-1)!=strlen(name)||strncmp(begin+1,name,strlen(name)))continue;
  /* Re-read stat after exe, to reject PID replacement during observation. */
  if(snprintf(path,sizeof(path),"%s/%s/exe",root,id)>=(int)sizeof(path))continue;
  ssize_t n=readlink(path,target,sizeof(target)-1);if(n<0)continue;target[n]=0;if(strcmp(target,exe))continue;
  snprintf(path,sizeof(path),"%s/%s/stat",root,id);f=fopen(path,"r");if(!f)continue;
  ok=fgets(again,sizeof(again),f)!=NULL;fclose(f);if(!ok)continue;
  char *last=strrchr(again,')');if(!last)continue;
  /* stat contains changing CPU counters; compare only PID/comm/starttime. */
  if((size_t)(last-again)!=(size_t)(tail-line)||strncmp(again,line,(size_t)(tail-line)+1))continue;
  char *save=NULL,*field=strtok_r(tail+1," \n",&save);
  for(int i=3;i<22&&field;i++)field=strtok_r(NULL," \n",&save);
  char *save2=NULL,*field2=strtok_r(last+1," \n",&save2);
  for(int i=3;i<22&&field2;i++)field2=strtok_r(NULL," \n",&save2);
  if(!field||!*field||strspn(field,"0123456789")!=strlen(field)||!field2||strcmp(field,field2))continue;
  if(++matches>1)break;
  if(snprintf(selected,sizeof(selected),"%ld:%s",pid,field)>=(int)sizeof(selected)){matches=0;break;}
 }
 closedir(dir);if(matches!=1)return 0;strcpy(value,selected);return 1;
}
