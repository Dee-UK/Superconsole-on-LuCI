/* SPDX-License-Identifier: GPL-2.0-only */
/* Actual OF inventory helper; reference and parse boundaries are ordinary memory. */
#include <stdbool.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "floor.h"
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"FAIL %d\n",__LINE__); exit(1); } } while (0)
#define pr_warn(...) ((void)0)
struct device_node { int refs; bool available; struct device_node *child,*next; int count,fail,args; };
struct thermal_cooling_device { struct device_node *np; };
struct of_phandle_args { struct device_node *np; int args_count; };
static struct device_node root,zones[5],maps[5],entries[10],fan,other;
static bool root_present;
static void of_node_put(struct device_node *n) { if (n) CHECK(--n->refs>=0); }
static struct device_node *get(struct device_node *n) { if (n) n->refs++; return n; }
static struct device_node *of_find_node_by_name(void *from,const char *name)
{ CHECK(!from && !strcmp(name,"thermal-zones")); return root_present ? get(&root) : NULL; }
static struct device_node *of_get_child_by_name(struct device_node *n,const char *name)
{ CHECK(!strcmp(name,"cooling-maps")); return get(n->child); }
static struct device_node *next(struct device_node *parent,struct device_node *previous,bool available)
{
	struct device_node *n=previous ? previous->next : parent ? parent->child : NULL;
	of_node_put(previous);
	while (n && available && !n->available) n=n->next;
	return get(n);
}
#define for_each_available_child_of_node(p,n) for ((n)=next(p,NULL,true);(n);(n)=next(p,n,true))
#define for_each_child_of_node(p,n) for ((n)=next(p,NULL,false);(n);(n)=next(p,n,false))
static int of_count_phandle_with_args(struct device_node *n,const char *property,const char *cells)
{ CHECK(!strcmp(property,"cooling-device") && !strcmp(cells,"#cooling-cells")); return n->count; }
static int of_parse_phandle_with_args(struct device_node *n,const char *property,const char *cells,int i,struct of_phandle_args *spec)
{
	CHECK(!strcmp(property,"cooling-device") && !strcmp(cells,"#cooling-cells") && i>=0 && i<n->count);
	if (n->fail==i+1) return -22;
	spec->np=get(i ? &other : &fan); spec->args_count=n->args; return 0;
}
#include "dt-bindings.inc"
static void initialize(void)
{
	memset(&root,0,sizeof(root));memset(zones,0,sizeof(zones));memset(maps,0,sizeof(maps));
	memset(entries,0,sizeof(entries));memset(&fan,0,sizeof(fan));memset(&other,0,sizeof(other));
	root_present=true;root.child=zones;
	for (unsigned int i=0;i<5;i++) {
		zones[i].available=true;zones[i].child=&maps[i];zones[i].next=i<4 ? &zones[i+1] : NULL;
		maps[i].child=&entries[i*2];entries[i*2].next=&entries[i*2+1];
		entries[i*2].count=entries[i*2+1].count=2;entries[i*2].args=entries[i*2+1].args=2;
	}
}
static void balanced(void)
{
	CHECK(!root.refs && !fan.refs && !other.refs);
	for (unsigned int i=0;i<5;i++) CHECK(!zones[i].refs && !maps[i].refs);
	for (unsigned int i=0;i<10;i++) CHECK(!entries[i].refs);
}
int main(void)
{
	struct thermal_cooling_device cdev={&fan};initialize();CHECK(sc_thermal_required_bindings(&cdev)==10);balanced();
	for (unsigned int i=0;i<5;i++) {
		initialize();zones[i].available=false;CHECK(sc_thermal_required_bindings(&cdev)==8);balanced();
	}
	for (unsigned int i=0;i<10;i++) {
		for (unsigned int failure=0;failure<4;failure++) {
			initialize();
			if (failure==0) entries[i].count=-22;
			if (failure==1) entries[i].fail=1;
			if (failure==2) entries[i].fail=2;
			if (failure==3) entries[i].args=1;
			CHECK(sc_thermal_required_bindings(&cdev)==UINT_MAX);balanced();
		}
	}
	initialize();root_present=false;CHECK(sc_thermal_required_bindings(&cdev)==1);balanced();
	cdev.np=NULL;CHECK(sc_thermal_required_bindings(&cdev)==1);balanced();
	for (unsigned int expected=0;expected<=32;expected++)
		for (unsigned int actual=0;actual<=32;actual++) {
			bool ready=sc_thermal_bindings_complete(actual,expected);
			CHECK(ready==(actual>0 && actual>=expected));
			CHECK(sc_thermal_fault_floor(0,2,true,ready,false)==(ready ? 0 : 2));
		}
	CHECK(!sc_thermal_bindings_complete(10,UINT_MAX));
	puts("PASS native DT binding inventory, references, parse failures and partial-probe floor");
	return 0;
}
