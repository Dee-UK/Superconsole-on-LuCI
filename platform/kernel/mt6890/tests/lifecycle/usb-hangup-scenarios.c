/* Native __tty_hangup drives the real gs_close. File-table and TTY release
 * boundary uses native callback dispatch; USB/I/O and process signals simulated. */
static void addfile(struct tty_struct *t,struct tty_file_private *p,struct file *f){
 p->file=f;p->list.next=&t->tty_files;p->list.prev=t->tty_files.prev;
 t->tty_files.prev->next=&p->list;t->tty_files.prev=&p->list;
}
static void release_callback(struct tty_struct *tty,struct file *filp){
 /* ACTUAL_RELEASE_CALLBACK */
}
static const struct tty_operations native_ops={.close=gs_close};
static void setup(struct tty_struct *t,struct file *console,struct file *normal,struct tty_file_private files[2]){
 int n=allocate();installed(t,n);t->ops=&native_ops;t->port->kopened=0;t->count=2;
 *console=(struct file){.f_op=&console_fops};*normal=(struct file){.f_op=&tty_fops};
 addfile(t,&files[0],console);addfile(t,&files[1],normal);
 assert(!gs_open(t,console)&&!gs_open(t,normal));assert(t->port->count==2);
}
int main(void){
 for(int i=0;i<MAX_U_SERIAL_PORTS;i++)mutex_init(&ports[i].lock);
 struct tty_struct t;struct file console,normal;struct tty_file_private files[2];
 /* Console hangup closes normal handles via the console file, while the
  * normal file later runs tty_release itself. Console is released first. */
 setup(&t,&console,&normal,files);__tty_hangup(&t,0);
 assert(tty_hung_up_p(&normal)&&!tty_hung_up_p(&console));assert(t.port->count==1);
 release_callback(&t,&console);assert(t.port->count==0);release_callback(&t,&normal);
#if !HANGUP_FIXED
 assert(warnings==1);puts("Original actual TTY console-hangup plus later FD release reproduces gs_close underflow WARN");return 0;
#else
 assert(!warnings&&((struct gs_port *)t.driver_data)->hangup_close_credits==0);
 gserial_free_line(t.index);cleanup(&t);
 /* Reverse release order; repeat hangup must not create a second credit. */
 setup(&t,&console,&normal,files);__tty_hangup(&t,0);__tty_hangup(&t,0);
 release_callback(&t,&normal);assert(t.port->count==1);release_callback(&t,&console);assert(t.port->count==0&&!warnings);
 gserial_free_line(t.index);cleanup(&t);
 /* Without a console the native core does not synthesize ->close calls.
  * Hung-up descriptors still need to close normally: no blanket skip. */
 setup(&t,&console,&normal,files);console.f_op=&tty_fops;__tty_hangup(&t,0);assert(t.port->count==2);
 release_callback(&t,&normal);assert(t.port->count==1);release_callback(&t,&console);assert(t.port->count==0&&!warnings);
 gserial_free_line(t.index);cleanup(&t);
 /* New failed open and old hung-up release interleave during retirement.
  * Their independent credits must not consume each other's accounting. */
 setup(&t,&console,&normal,files);__tty_hangup(&t,0);pthread_t th=retiring(t.index);
 struct file failed={.f_op=&tty_fops};assert(gs_open(&t,&failed)==-ENODEV);
 release_callback(&t,&normal);assert(t.port->count==1);release_callback(&t,&failed);assert(t.port->count==1);
 release_callback(&t,&console);assert(!pthread_join(th,NULL));assert(!warnings);cleanup(&t);
 /* A successful post-hangup open is real I/O, not a credit to discard. */
 setup(&t,&console,&normal,files);__tty_hangup(&t,0);struct file fresh={.f_op=&tty_fops};assert(!gs_open(&t,&fresh));clear_bit(TTY_HUPPED,&t.flags);
 release_callback(&t,&fresh);assert(t.port->count==1);release_callback(&t,&normal);assert(t.port->count==1);release_callback(&t,&console);assert(!warnings);
 gserial_free_line(t.index);cleanup(&t);
 /* An unjustified hung-up close still diagnoses genuine underflow. */
 int n=allocate();installed(&t,n);t.ops=&native_ops;struct file invalid={.f_op=&hung_up_tty_fops};release_callback(&t,&invalid);assert(warnings==1);
 gserial_free_line(n);cleanup(&t);
 puts("6 native TTY hangup/release scenarios PASS; genuine underflow WARN retained");return 0;
#endif
}
