package org.example.store.repository;

import org.example.store.model.entity.Court;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

import java.util.List;

@Repository
public interface CourtRepo extends JpaRepository<Court, Long> {
    List<Court> findAllByActiveTrue();
}
