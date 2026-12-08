package org.example.store.mapper;

import org.example.store.model.dto.CourtDTO;
import org.example.store.model.entity.Court;
import org.mapstruct.Mapper;

@Mapper(componentModel = "spring")
public interface CourtMapper {
    CourtDTO toDTO(Court court);

    Court toEntity(CourtDTO courtDTO);
}
