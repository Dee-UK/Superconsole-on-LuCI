package control

import "testing"

func TestSessionLeaseUsesExistingWriteAndGuardFences(t *testing.T) {
	store := Store{Dir: t.TempDir()}
	for _, name := range []string{operationLock, guardLock} {
		lock, free, err := store.take(name)
		if err != nil || !free {
			t.Fatalf("take %s: %v", name, err)
		}
		if release, err := store.TakeSessionLease(); err == nil {
			release()
			t.Fatalf("session ran despite %s", name)
		}
		lock.Close()
	}
	lease, err := store.TakeSessionLease()
	if err != nil {
		t.Fatal(err)
	}
	for _, name := range []string{operationLock, guardLock} {
		if lock, free, err := store.take(name); err != nil || free {
			if lock != nil {
				lock.Close()
			}
			t.Fatalf("session did not hold %s: %v", name, err)
		}
	}
	lease()
	lease, err = store.TakeSessionLease()
	if err != nil {
		t.Fatal(err)
	}
	lease()
}
