package org.example.store.controller;

import io.swagger.v3.oas.annotations.tags.Tag;
import jakarta.validation.constraints.Positive;
import lombok.RequiredArgsConstructor;
import org.example.store.model.dto.CourtDTO;
import org.example.store.service.CourtService;
import org.springframework.http.ResponseEntity;
import org.springframework.validation.annotation.Validated;
import org.springframework.web.bind.annotation.*;

import java.util.List;

@RestController
@RequestMapping("api/v1/courts")
@Tag(name = "Courts", description = "Operations About Courts")
@RequiredArgsConstructor
@Validated
public class CourtController {
    private final CourtService courtService;

    @GetMapping
    public ResponseEntity<List<CourtDTO>> findAll() {
        return ResponseEntity.ok(courtService.findAll());
    }

    @GetMapping("/active")
    public ResponseEntity<List<CourtDTO>> findAllActive() {
        return ResponseEntity.ok(courtService.findAllActive());
    }

    @GetMapping("/{id}")
    public ResponseEntity<CourtDTO> findById(
            @Positive(message = "Court ID must be a positive number.") @PathVariable Long id) {
        return courtService.findById(id).map(ResponseEntity::ok).orElse(ResponseEntity.notFound().build());
    }
}
