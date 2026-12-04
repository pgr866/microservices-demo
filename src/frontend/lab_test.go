package main

import "testing"

func TestVisit(t *testing.T) {
	done := make(chan struct{}, 2)
	go visit(done)
	go visit(done)
	<-done
	<-done
}
