package org.example.store.service;

import lombok.RequiredArgsConstructor;
import org.example.store.mapper.CourtMapper;
import org.example.store.model.dto.CourtDTO;
import org.example.store.repository.CourtRepo;
import org.springframework.stereotype.Service;

import java.util.List;
import java.util.Optional;

@Service
@RequiredArgsConstructor
public class CourtService {
    private final CourtRepo courtRepo;
    private final CourtMapper courtMapper;

    public List<CourtDTO> findAll() {
        return courtRepo.findAll().stream().map(courtMapper::toDTO).toList();
    }

    public List<CourtDTO> findAllActive() {
        return courtRepo.findAllByActiveTrue().stream().map(courtMapper::toDTO).toList();
    }

    public Optional<CourtDTO> findById(Long id) {
        return courtRepo.findById(id).map(courtMapper::toDTO);
    }
}
