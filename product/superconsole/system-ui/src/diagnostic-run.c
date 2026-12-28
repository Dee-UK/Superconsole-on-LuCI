/* Reuse the accepted deadline implementation without changing network helpers.
 * A closed RPC output pipe must be handled as a failed write, so the runner
 * terminates its own diagnostic child group instead of dying from SIGPIPE. */
#define main deadline_main
#include "cutover-run.c"
#undef main
int main(int argc,char **argv){signal(SIGPIPE,SIG_IGN);return deadline_main(argc,argv);}
